"""Action-dependent queue simulation on recorded arrivals, NOT a live network experiment.

Scores remain frozen baseline observations. TCP retries, HTTP backpressure, and
SYN half-open state do not respond to actions in this initial replay model.
"""
from collections import deque
import heapq
import numpy as np

ACTION_NAMES = ('loose', 'medium', 'strict')
RISK_EDGES = (1 / 3, 2 / 3)
LOAD_EDGES = (.6, .9)
SUCCESS_EDGES = (.8, .95)


def level(value, edges):
    return int(value >= edges[0]) + int(value >= edges[1])


def encode(risk, load, success, previous):
    return ((level(risk, RISK_EDGES) * 3 + level(load, LOAD_EDGES)) * 3
            + level(success, SUCCESS_EDGES)) * 3 + int(previous)


def greedy(q, state, default):
    row = q[state]
    # Prefer the explicit risk-only fallback when scores tie (including unseen states).
    best = np.flatnonzero(row == row.max())
    return int(default if default in best else best[0])


class SlidingQuota:
    def __init__(self):
        self.history = deque()
        self.total = 0.

    def admit(self, now, units, limit):
        while self.history and self.history[0][0] <= now - 1 + 1e-12:
            self.total -= self.history.popleft()[1]
        if self.total + units > limit + 1e-9:
            return False
        self.history.append((now, units))
        self.total += units
        return True


class Replay:
    """One protocol, one episode, one FCFS server and identical per-source limiters."""
    def __init__(self, episode, config):
        self.episode, self.config = episode, config
        self.ips = sorted({event[1] for event in episode['events']})
        self.position = {ip: i for i, ip in enumerate(self.ips)}
        self.previous = np.ones(len(self.ips), dtype=int)
        self.quotas = [SlidingQuota() for _ in self.ips]
        self.buckets = {t: [] for t in range(5, episode['duration'])}
        for event in episode['events']:
            if int(event[0]) in self.buckets:
                self.buckets[int(event[0])].append(event)
        self.time = 5
        self.server_free = 5.
        self.load, self.success = 0., 1.
        self.feedback = []
        self.stats = dict(probe_attempts=0, probe_successes=0, normal_units=0., normal_served_units=0.,
                          attack_units=0., attack_admitted_units=0., total_units=0.,
                          admitted_units=0., capacity_rejections=0, normal_limited=0,
                          normal_capacity_failed=0, changes=0, decisions=0)

    def observation(self):
        observed = self.episode['scores'].get(str(self.time), {})
        active = np.array([ip in observed for ip in self.ips])
        scores = np.array([observed.get(ip, .5) for ip in self.ips])
        states = np.array([encode(score, self.load, self.success, old)
                           for score, old in zip(scores, self.previous)])
        return states, scores, active

    def step(self, actions, *, unlimited=False):
        states, scores, active = self.observation()
        changes = (actions != self.previous) & active
        self.stats['changes'] += int(changes.sum())
        self.stats['decisions'] += int(active.sum())
        for when, ip, units, probe, attack in self.buckets[self.time]:
            i = self.position[ip]
            admitted = unlimited or self.quotas[i].admit(when, units, self.config['limits'][actions[i]])
            self.stats['total_units'] += units
            self.stats['admitted_units'] += units * admitted
            self.stats['attack_units'] += units * attack
            self.stats['attack_admitted_units'] += units * attack * admitted
            self.stats['normal_units'] += units * probe
            completion = max(when, self.server_free) + units / self.config['capacity']
            served = admitted and completion <= when + 1.
            if served:
                self.server_free = completion
            elif admitted:
                self.stats['capacity_rejections'] += 1
            if probe:
                self.stats['probe_attempts'] += 1
                self.stats['probe_successes'] += int(served)
                self.stats['normal_limited'] += int(not admitted)
                self.stats['normal_capacity_failed'] += int(admitted and not served)
                self.stats['normal_served_units'] += units * served
                # Feedback arrives only at completion or at the one-second deadline.
                heapq.heappush(self.feedback, (completion if served else when + 1., int(served)))
        self.time += 1
        done = self.time >= self.episode['duration']
        received = []
        # At termination wait for all final outcomes; do not hide late failures.
        feedback_until = self.time + 1 if done else self.time
        while self.feedback and self.feedback[0][0] <= feedback_until:
            received.append(heapq.heappop(self.feedback)[1])
        if received:
            self.success = sum(received) / len(received)
        # Observable queued work / capacity, normalized by the one-second deadline.
        self.load = min(1., max(0., self.server_free - self.time))
        self.previous = actions.copy()
        reward = 2 * self.success - self.load - .02 * changes.astype(float)
        next_states, _, _ = self.observation()
        return reward, next_states, done, {'probe_feedback': len(received),
                                         'success': self.success, 'queue_pressure': self.load,
                                         'reward_mean': float(reward[active].mean()) if active.any() else 0.}

    def metrics(self):
        s = self.stats
        return s | {'normal_success': s['probe_successes'] / max(1, s['probe_attempts']),
                    'normal_limited_rate': s['normal_limited'] / max(1, s['probe_attempts']),
                    'normal_capacity_failure_rate': s['normal_capacity_failed'] / max(1, s['probe_attempts']),
                    'normal_units_served': s['normal_served_units'] / max(1, s['normal_units']),
                    'attack_units_limited': 1 - s['attack_admitted_units'] / max(1, s['attack_units']),
                    'switch_rate': s['changes'] / max(1, s['decisions'])}


def episode_run(episode, config, policy, q=None, *, rng=None, epsilon=0., learn=False,
                visits=None, record=False):
    env = Replay(episode, config)
    rewards, loads, trace = [], [], []
    while env.time < episode['duration']:
        states, scores, active = env.observation()
        defaults = np.array([level(score, RISK_EDGES) for score in scores])
        actions = np.ones(len(scores), dtype=int)  # Unknown/new source: medium until observed.
        for i in np.flatnonzero(active):
            if policy == 'q':
                actions[i] = int(rng.integers(3)) if learn and rng.random() < epsilon else greedy(q, states[i], defaults[i])
            elif policy == 'mlp_static':
                actions[i] = defaults[i]
            elif policy in ACTION_NAMES:
                actions[i] = ACTION_NAMES.index(policy)
            elif policy != 'unlimited':
                raise ValueError(policy)
        before = env.time
        reward, next_states, done, info = env.step(actions, unlimited=policy == 'unlimited')
        if learn:
            # Shared table; average targets per cell so IP count/order does not multiply alpha.
            targets = reward + (0 if done else .9 * q[next_states].max(axis=1))
            cells = {}
            for i in np.flatnonzero(active):
                cells.setdefault((states[i], actions[i]), []).append(targets[i])
            for (state, action), values in cells.items():
                q[state, action] += .1 * (np.mean(values) - q[state, action])
                visits[state, action] += len(values)
        rewards.append(info['reward_mean'])
        loads.append(info['queue_pressure'])
        if record:
            trace.append({'second': before, **info,
                          'choices': {env.ips[i]: {'risk': float(scores[i]), 'state': int(states[i]),
                                                  'action': int(actions[i]),
                                                  'limit': config['limits'][actions[i]]}
                                      for i in np.flatnonzero(active)}})
    return env.metrics() | {'mean_reward': float(np.mean(rewards)),
                            'mean_queue_pressure': float(np.mean(loads))}, trace
