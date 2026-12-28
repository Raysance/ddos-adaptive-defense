"""Paired difference-reward Q learning; inherits v2 states and policy constraints.

The reference branch keeps this source's current quota. All other actions and
arrivals are identical. This is a local credit signal; equivalence to the global
long-horizon optimum is NOT asserted. Select using global validation success.
"""
import numpy as np
from qlearning.q_policy_v2 import ReplayV2, choose, step_outcomes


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
            focal = int(rng.choice(available))
            state, previous = int(states[focal]), int(env.previous[focal])
            allowed = [a for a in range(3) if abs(a - previous) <= 1]
            behavior = int(rng.choice(allowed)) if rng.random() < epsilon else int(actions[focal])
            trials = {}
            for action in allowed:
                branch = env.fork()
                variant = actions.copy()
                variant[focal] = action
                reward, next_states, done, info = step_outcomes(branch, variant, reference_rate)
                trials[action] = (branch, reward, int(next_states[focal]), branch.observation()[2][focal])
            reference_reward = trials[previous][1]
            targets = {}
            for action, (branch, reward, next_state, next_active) in trials.items():
                next_old = int(branch.previous[focal])
                next_allowed = [a for a in range(3) if abs(a - next_old) <= 1]
                continuation = .9 * max(q[next_state, a] for a in next_allowed) if next_active else 0.
                targets[action] = reward - reference_reward + continuation
            for action, target in targets.items():
                visits[state, action] += 1
                alpha = min(.2, 1 / np.sqrt(visits[state, action]))
                q[state, action] += alpha * (target - q[state, action])
            env, reward, _, _ = trials[behavior]
            rewards.append(reward)
    return float(np.mean(rewards))
