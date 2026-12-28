"""Paired Q learning with monotonic risk, queue AND previous-quota action axes.

Compared with v2, an unchanged risk/queue cannot induce a two-action cycle.
The direction constraint is an explicit prior, not a learned discovery.
"""
import itertools
import numpy as np
from qlearning.q_policy_v2 import (N_STATES, RISK_EDGES, LOAD_EDGES, SWITCH_COST,
                         prior_table, train_pass, run_episode, assert_policy as assert_v2)


# One load level has three previous-action columns. Enumerate the eight
# ordered triples satisfying one-level inertia, then the 190 monotone load
# slices. Dynamic programming joins four such slices along the risk axis.
TRIPLES = [x for x in itertools.product(range(3), repeat=3)
           if all(abs(x[i] - i) <= 1 for i in range(3)) and list(x) == sorted(x)]
SLICES = np.array([x for x in itertools.product(TRIPLES, repeat=4)
                   if all(all(x[i][j] <= x[i + 1][j] for j in range(3)) for i in range(3))])
PRECEDES = (SLICES[:, None] <= SLICES[None, :]).all(axis=(2, 3))


def assert_policy(policy):
    assert_v2(policy)
    assert np.all(np.diff(np.asarray(policy).reshape(4, 4, 3), axis=2) >= 0), \
        'A stricter previous quota produced a looser next quota'


def extract_policy(q):
    q = np.asarray(q)
    if q.shape != (48, 3) or not np.isfinite(q).all():
        raise ValueError('Expected a finite 48x3 Q table')
    grid, prior = q.reshape(4, 4, 3, 3), prior_table().reshape(4, 4, 3)
    score = np.zeros(len(SLICES))
    tie = np.zeros(len(SLICES), dtype=int)
    paths = [[] for _ in SLICES]
    for risk in range(4):
        local = grid[risk][np.arange(4)[None, :, None], np.arange(3)[None, None, :], SLICES].sum(axis=(1, 2))
        local_tie = -np.abs(SLICES - prior[risk]).sum(axis=(1, 2))
        if risk == 0:
            score, tie, paths = local, local_tie, [[i] for i in range(len(SLICES))]
            continue
        values = np.where(PRECEDES, score[:, None], -np.inf)
        best_scores = values.max(axis=0)
        ties = np.where(PRECEDES & (values == best_scores[None]), tie[:, None], -10000)
        before = ties.argmax(axis=0)
        score = best_scores + local
        tie = tie[before] + local_tie
        paths = [paths[i] + [j] for j, i in enumerate(before)]
    best = max(range(len(SLICES)), key=lambda i: (score[i], tie[i]))
    policy = SLICES[paths[best]].reshape(48).astype(np.int8)
    assert_policy(policy)
    return policy
