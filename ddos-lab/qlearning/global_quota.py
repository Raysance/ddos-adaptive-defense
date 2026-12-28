"""Fixed protocol-wide sliding quota for the replay baseline (no MLP, no Q)."""
import math
import numpy as np
from qlearning.q_replay import Replay, SlidingQuota


class GlobalQuotaReplay(Replay):
    """Share one admission history across every source; reuse the same server model."""
    def __init__(self, episode, config):
        self.shared_limit = math.floor(config['capacity'])
        if self.shared_limit <= 0:
            raise ValueError('Shared capacity must admit at least one unit per second')
        # Integral request/packet/byte quotas; server capacity itself stays unchanged.
        super().__init__(episode, dict(config, limits=[self.shared_limit] * 3))
        self.shared_quota = SlidingQuota()
        self.quotas = [self.shared_quota for _ in self.ips]

    def observation(self):
        # Replay.step uses this common interface for accounting only. No score or
        # source role is consulted; there is no model-dependent action selection.
        n = len(self.ips)
        return np.zeros(n, dtype=int), np.zeros(n), np.ones(n, dtype=bool)


def global_episode(episode, config, *, record=False):
    env = GlobalQuotaReplay(episode, config)
    actions = np.ones(len(env.ips), dtype=int)
    rewards, loads, trace = [], [], []
    while env.time < episode['duration']:
        when = env.time
        offered_before, admitted_before = env.stats['total_units'], env.stats['admitted_units']
        _, _, _, info = env.step(actions)
        rewards.append(2 * info['success'] - info['queue_pressure'])
        loads.append(info['queue_pressure'])
        if record:
            trace.append({'second': when, 'shared_limit': env.shared_limit,
                          'offered_units': env.stats['total_units'] - offered_before,
                          'admitted_units': env.stats['admitted_units'] - admitted_before,
                          'probe_feedback': info['probe_feedback'],
                          'success': info['success'], 'queue_pressure': info['queue_pressure']})
    # One fixed protocol configuration, not one learned decision per source.
    metrics = env.metrics() | {'decisions': 0, 'changes': 0, 'switch_rate': 0.,
                               'mean_reward': float(np.mean(rewards)),
                               'mean_queue_pressure': float(np.mean(loads))}
    return metrics, trace
