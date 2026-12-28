"""Check that IP splitting, scores and labels do not grant extra shared quota."""
from copy import deepcopy
import numpy as np
from qlearning.global_quota import GlobalQuotaReplay, global_episode


def make_episode(events):
    # Deliberately no MLP scores: this baseline must not require them.
    return {'duration': 7, 'events': events}


def test_all_sources_share_one_history():
    e = make_episode([[5., 'a', 1, False, True], [5.1, 'a', 1, False, True],
                      [5.2, 'b', 1, True, False]])
    env = GlobalQuotaReplay(e, {'capacity': 2})
    assert len({id(q) for q in env.quotas}) == 1
    env.step(np.ones(2, dtype=int))
    assert env.stats['admitted_units'] == 2
    assert env.stats['normal_limited'] == 1  # A new, normal source gets no separate allowance.


def test_ip_rotation_does_not_increase_quota():
    a = make_episode([[5 + i * .01, 'source', 1, False, True] for i in range(20)])
    b = deepcopy(a)
    for i, event in enumerate(b['events']):
        event[1] = f'new-ip-{i}'
    x, xt = global_episode(a, {'capacity': 5}, record=True)
    y, yt = global_episode(b, {'capacity': 5}, record=True)
    assert x == y and xt == yt and x['admitted_units'] == 5


def test_sliding_window_does_not_reset_at_integer_second():
    e = make_episode([[5.9, 'a', 2, True, False], [6.1, 'b', 1, True, False],
                      [6.91, 'c', 1, True, False]])
    result, _ = global_episode(e, {'capacity': 2})
    assert result['admitted_units'] == 3 and result['normal_limited'] == 1


def test_risk_and_attack_labels_do_not_control_admission():
    a = make_episode([[5 + i * .03, 'a', 1, True, False] for i in range(20)])
    a['scores'] = {'5': {'a': .01}, '6': {'a': .99}}
    b = deepcopy(a)
    b['scores'] = {'5': {'a': .99}, '6': {'a': .01}}
    for event in b['events']:
        event[4] = not event[4]
    x, xt = global_episode(a, {'capacity': 5}, record=True)
    y, yt = global_episode(b, {'capacity': 5}, record=True)
    assert xt == yt
    for key in ('admitted_units', 'probe_successes', 'normal_limited', 'normal_capacity_failed'):
        assert x[key] == y[key]


def test_datagram_is_not_partially_admitted_and_config_is_unchanged():
    e = make_episode([[5., 'a', 700, False, True], [5.1, 'b', 400, True, False]])
    config = {'capacity': 1000, 'limits': [9999, 8888, 7777]}
    before = deepcopy(config)
    result, _ = global_episode(e, config)
    assert result['admitted_units'] == 700 and result['normal_limited'] == 1
    assert config == before
