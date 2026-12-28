import numpy as np
from evaluation.evaluate_q_duration import simulate
from qlearning.q_policy_v2 import run_episode, prior_table
from qlearning.q_replay import episode_run
from qlearning.global_quota import global_episode
from tests.test_q_replay import episode, CONFIG


def test_temporal_accounting_matches_original_controllers():
    e = episode()
    e['duration'] = 32
    e['events'] += [[15.9, 'client', 3, True, False], [16.1, 'client', 2, True, False],
                    [31.95, 'source', 10, False, True]]
    e['scores'].update({str(t): {'client': .2, 'source': .9} for t in range(7, 33)})
    for kind, original in [('global', lambda: global_episode(e, CONFIG)),
                           ('fixed', lambda: episode_run(e, CONFIG, 'mlp_static')),
                           ('q', lambda: run_episode(e, CONFIG, prior_table(), 10.))]:
        actual, steps = simulate(e, CONFIG, kind, prior_table())
        expected, _ = original()
        assert len(steps) == 27
        for key in actual:
            assert np.isclose(actual[key], expected[key]), key
        assert sum(r['probe_attempts'] for r in steps if r['second'] < 16) + sum(
            r['probe_attempts'] for r in steps if r['second'] >= 16) == actual['probe_attempts']


def test_sliding_quota_not_reset_at_sixteen_seconds():
    e = episode()
    e.update(duration=32, events=[[15.9, 'client', 10, True, False], [16.1, 'client', 1, True, False]],
             scores={str(t): {'client': .5} for t in range(5, 33)})
    result, steps = simulate(e, {'capacity': 100., 'limits': [20., 10., 5.]}, 'fixed')
    assert result['normal_limited'] == 1
    assert next(r for r in steps if r['second'] == 16)['normal_limited'] == 1


def test_queue_not_reset_at_sixteen_seconds():
    e = episode()
    e.update(duration=32, events=[[15.9, 'client', 9, True, False], [16.0, 'client', 9, True, False]],
             scores={str(t): {'client': .1} for t in range(5, 33)})
    result, steps = simulate(e, {'capacity': 10., 'limits': [100., 100., 100.]}, 'fixed')
    assert result['normal_capacity_failed'] == 1
    assert next(r for r in steps if r['second'] == 16)['normal_capacity_failed'] == 1
