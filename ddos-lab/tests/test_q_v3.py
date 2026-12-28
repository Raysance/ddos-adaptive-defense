import copy
import numpy as np
from qlearning.q_policy_v2 import prior_table
from qlearning.q_policy_v3 import train_pass


def learn(events):
    e = {'duration': 6, 'events': sorted(events, key=lambda v: v[0]),
         'scores': {'5': {'focal': .9}, '6': {'focal': .9}}}
    q, visits = np.zeros((48, 3)), np.zeros((48, 3), dtype=int)
    train_pass([e], {'capacity': 10000, 'limits': [100, 50, 25]}, q, prior_table(),
               visits, 10., np.random.default_rng(71), 1.)
    return q, visits


def test_unrelated_service_success_not_credited_to_focal_action():
    events = [[5.1, 'focal', 1, True, False]]
    background = [[5.2 + i * .01, 'other', 1, True, False] for i in range(20)]
    q, visits = learn(events)
    other_q, other_visits = learn(events + background)
    assert np.allclose(q, other_q, atol=1e-14)
    assert np.array_equal(visits, other_visits)
    state = int(np.flatnonzero(visits.sum(axis=1))[0])
    assert q[state, 1] == 0  # Holding quota has zero immediate marginal effect.
    assert q[state, 0] < 0 and q[state, 2] < 0  # Only needless switching is penalized.


def test_attack_labels_not_used():
    events = [[5.1, 'focal', 1, True, False], [5.2, 'other', 1, False, True]]
    changed = copy.deepcopy(events)
    for e in changed:
        e[4] = not e[4]
    q, visits = learn(events)
    other_q, other_visits = learn(changed)
    assert np.array_equal(q, other_q) and np.array_equal(visits, other_visits)
