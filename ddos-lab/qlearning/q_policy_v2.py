"""Paired counterfactual tabular Q learning in the unchanged, explicit replay model.

Deployment uses a monotone action table derived from raw Q values. Monotonicity
is an imposed policy prior, not a claim that unconstrained Q learning discovered it.
"""
import copy
import itertools
import numpy as np
from qlearning.q_replay import Replay

RISK_EDGES = (.25, .5, .75)
LOAD_EDGES = (.3, .6, .9)
N_STATES = 48
N_ACTIONS = 3
SWITCH_COST = .02  # Equivalent to 0.02 normal request outcomes, BEFORE normalization.


def bin_index(value, edges):
    return sum(value >= edge for edge in edges)


def encode(risk, load, previous):
    return (bin_index(risk, RISK_EDGES) * 4 + bin_index(load, LOAD_EDGES)) * 3 + int(previous)


def prior_action(risk_bin, previous):
    # Frozen prior for unvisited/tied rows and an explicit same-actuator baseline.
    target = (0, 1, 1, 2)[risk_bin]
    return max(previous - 1, min(previous + 1, target))


def prior_table():
    return np.array([prior_action(r, old) for r in range(4) for load in range(4)
                     for old in range(3)], dtype=np.int8)


def extract_policy(q):
    """Exact dynamic program: maximize sum Q over a risk/load-monotone grid.

    Each previous-action slice has at most 15 possible nondecreasing load rows.
    Movement is at most one action level per decision. Equal-value solutions
    prefer the declared prior; raw learned scores are never rewritten.
    """
    q = np.asarray(q)
    if q.shape != (48, 3) or not np.isfinite(q).all():
        raise ValueError('Expected a finite 48x3 Q table')
    policy = np.empty(48, dtype=np.int8)
    for old in range(3):
        options = list(itertools.combinations_with_replacement(
            [a for a in range(3) if abs(a - old) <= 1], 4))
        dp = {}
        for r in range(4):
            current = {}
            for row in options:
                score = sum(float(q[(r * 4 + load) * 3 + old, a]) for load, a in enumerate(row))
                tie = -sum(abs(a - prior_action(r, old)) for a in row)
                if r == 0:
                    current[row] = (score, tie, (row,))
                else:
                    candidates = [(v[0] + score, v[1] + tie, v[2] + (row,))
                                  for before, v in dp.items() if all(a <= b for a, b in zip(before, row))]
                    current[row] = max(candidates, key=lambda v: (v[0], v[1]))
            dp = current
        chosen = max(dp.values(), key=lambda v: (v[0], v[1]))[2]
        for r, row in enumerate(chosen):
            for load, action in enumerate(row):
                policy[(r * 4 + load) * 3 + old] = action
    assert_policy(policy)
    return policy


def assert_policy(policy):
    p = np.asarray(policy).reshape(4, 4, 3)
    assert np.all((p >= 0) & (p < 3))
    assert np.all(np.diff(p, axis=0) >= 0), 'Risk increase relaxed quota'
    assert np.all(np.diff(p, axis=1) >= 0), 'Queue increase relaxed quota'
    assert all(abs(int(p[r, load, old]) - old) <= 1
               for r in range(4) for load in range(4) for old in range(3))


class ReplayV2(Replay):
    def observation(self):
        observed = self.episode['scores'].get(str(self.time), {})
        active = np.array([ip in observed for ip in self.ips])
        scores = np.array([observed.get(ip, .5) for ip in self.ips])
        states = np.array([encode(score, self.load, old) for score, old in zip(scores, self.previous)])
        return states, scores, active

    def fork(self):
        # Mutable physical state copied; immutable recorded arrivals shared.
        result = copy.copy(self)
        result.previous = self.previous.copy()
        result.quotas = copy.deepcopy(self.quotas)
        result.feedback = self.feedback.copy()
        result.stats = self.stats.copy()
        return result


def choose(env, policy):
    states, scores, active = env.observation()
    actions = np.ones(len(env.ips), dtype=int)
    actions[active] = policy[states[active]]
    return states, scores, active, actions


def step_outcomes(env, actions, reference_rate):
    """Reward for the arriving cohort. No attack labels or risk-based bonus.

    FCFS makes each admitted arrival's completion/deadline outcome determined
    now; later arrivals cannot overtake it. Live deployment would wait for the
    deadline then assign that feedback to its originating interval.
    """
    before = env.stats.copy()
    states, scores, active = env.observation()
    switches = int(((actions != env.previous) & active).sum())
    _, next_states, done, info = env.step(actions)
    successes = env.stats['probe_successes'] - before['probe_successes']
    attempts = env.stats['probe_attempts'] - before['probe_attempts']
    reward = (2 * successes - attempts - SWITCH_COST * switches) / reference_rate
    return reward, next_states, done, info | {
        'cohort_attempts': attempts, 'cohort_successes': successes,
        'reward': reward, 'switches': switches}


def run_episode(episode, config, policy, reference_rate, record=False):
    env = ReplayV2(episode, config)
    trace, rewards, loads = [], [], []
    while env.time < episode['duration']:
        states, scores, active, actions = choose(env, policy)
        t = env.time
        reward, _, _, info = step_outcomes(env, actions, reference_rate)
        rewards.append(reward)
        loads.append(info['queue_pressure'])
        if record:
            trace.append({'second': t, **info, 'choices': {
                env.ips[i]: {'risk': float(scores[i]), 'state': int(states[i]),
                            'action': int(actions[i]), 'limit': config['limits'][actions[i]]}
                for i in np.flatnonzero(active)}})
    return env.metrics() | {'mean_reward_v2': float(np.mean(rewards)),
                            'mean_queue_pressure': float(np.mean(loads))}, trace


def train_pass(episodes, config, q, policy, visits, reference_rate, rng, epsilon):
    rewards = []
    for index in rng.permutation(len(episodes)):
        env = ReplayV2(episodes[index], config)
        while env.time < env.episode['duration']:
            states, scores, active, actions = choose(env, policy)
            available = np.flatnonzero(active)
            if not len(available):
                reward, _, _, _ = step_outcomes(env, actions, reference_rate)
                rewards.append(reward)
                continue
            focal = int(rng.choice(available))  # Select before seeing next arrivals.
            state, previous = int(states[focal]), int(env.previous[focal])
            allowed = [a for a in range(3) if abs(a - previous) <= 1]
            behavior = int(rng.choice(allowed)) if rng.random() < epsilon else int(actions[focal])
            trials = {}
            for action in allowed:
                branch = env.fork()
                variant = actions.copy()
                variant[focal] = action
                reward, next_states, done, info = step_outcomes(branch, variant, reference_rate)
                next_active = branch.observation()[2][focal]
                next_state = int(next_states[focal])
                next_old = int(branch.previous[focal])
                next_allowed = [a for a in range(3) if abs(a - next_old) <= 1]
                # Capture end is a time-limit truncation, not evidence that a
                # deployed service terminates. Bootstrap from observed t=16.
                continuation = .9 * max(q[next_state, a] for a in next_allowed) if next_active else 0.
                trials[action] = (reward + continuation, branch, reward)
            # All targets computed before any cell update; peers/arrivals identical.
            for action, (target, _, _) in trials.items():
                visits[state, action] += 1
                alpha = min(.2, 1 / np.sqrt(visits[state, action]))
                q[state, action] += alpha * (target - q[state, action])
            _, env, reward = trials[behavior]
            rewards.append(reward)
    return float(np.mean(rewards))
