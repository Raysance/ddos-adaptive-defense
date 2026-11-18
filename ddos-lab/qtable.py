#!/usr/bin/env python3
"""Tabular Q-learning scaffold; this is not a trained defense policy."""
from pathlib import Path
import numpy as np


def state_index(pps_level, cpu_level, success_level, current_profile):
    levels = (pps_level, cpu_level, success_level, current_profile)
    if any(v not in (0, 1, 2) for v in levels):
        raise ValueError('Each state component must be 0, 1, or 2')
    return ((pps_level * 3 + cpu_level) * 3 + success_level) * 3 + current_profile


def update(q, state, action, reward, next_state, *, alpha=0.1, gamma=0.9, terminal=False):
    target = reward if terminal else reward + gamma * float(q[next_state].max())
    q[state, action] += alpha * (target - q[state, action])


if __name__ == '__main__':
    target = Path(__file__).resolve().parent / 'results/qtable-untrained.npy'
    target.parent.mkdir(exist_ok=True)
    if not target.exists():
        np.save(target, np.zeros((81, 3), dtype=np.float32))
    print(f'未训练 Q 表: {target} (81 states × 3 actions)')
