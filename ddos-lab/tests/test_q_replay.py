"""Causality, reward isolation, admission accounting and Q-update checks."""
import copy
import numpy as np
from qlearning.q_replay import Replay, SlidingQuota, encode, episode_run


CONFIG = {'capacity': 10., 'limits': [20., 10., 5.]}


def episode():
    events = [[5 + i * .02, 'client', 1, True, False] for i in range(20)]
    events += [[5 + i * .01, 'source', 1, False, True] for i in range(40)]
    events += [[6 + i * .03, 'client', 1, True, False] for i in range(20)]
    return {'episode': 'example', 'protocol': 'http', 'difficulty': 1, 'split': 'train',
            'duration': 7, 'events': sorted(events, key=lambda e: e[0]),
            'scores': {'5': {'client': .1, 'source': .9},
                       '6': {'client': .2, 'source': .9}, '7': {'client': .2}}}


def test_exact_trailing_window_and_changed_limit():
    limiter = SlidingQuota()
    assert limiter.admit(.9, 4, 5)
    assert not limiter.admit(1.1, 2, 5)  # Crossing an integer second does not reset quota.
    assert not limiter.admit(1.2, 1, 3)  # Tightening preserves previous admitted units.
    assert limiter.admit(1.9, 3, 3)


def test_state_space():
    states = {encode(r, l, s, a) for r in (0, .5, 1) for l in (0, .7, 1)
              for s in (.5, .9, 1) for a in range(3)}
    assert states == set(range(81))


def test_future_arrivals_are_not_in_current_observation():
    original, changed = episode(), episode()
    changed['events'] = [e for e in changed['events'] if e[0] < 6]
    a, b = Replay(original, CONFIG), Replay(changed, CONFIG)
    assert all(np.array_equal(x, y) for x, y in zip(a.observation(), b.observation()))


def test_attack_labels_do_not_affect_actions_reward_or_training():
    original, changed = episode(), copy.deepcopy(episode())
    for event in changed['events']:
        event[4] = not event[4]
    outputs = []
    for e in (original, changed):
        q, visits = np.zeros((81, 3)), np.zeros((81, 3), dtype=int)
        result, trace = episode_run(e, CONFIG, 'q', q, rng=np.random.default_rng(43),
                                    epsilon=1, learn=True, visits=visits, record=True)
        outputs.append((q, visits, result, trace))
    assert np.array_equal(outputs[0][0], outputs[1][0])
    assert np.array_equal(outputs[0][1], outputs[1][1])
    assert outputs[0][3] == outputs[1][3]


def test_no_probe_whitelist_and_failures_accounted():
    result, _ = episode_run(episode(), CONFIG, 'strict')
    assert result['normal_limited'] > 0
    assert result['probe_attempts'] == (result['probe_successes'] + result['normal_limited']
                                       + result['normal_capacity_failed'])
    assert abs(result['normal_success'] + result['normal_limited_rate']
               + result['normal_capacity_failure_rate'] - 1) < 1e-12


def test_next_interval_feedback_not_peeked():
    e = episode()
    e['events'] = [[5.99, 'client', 1, True, False]]
    env = Replay(e, CONFIG)
    _, _, _, info = env.step(np.array([2]))
    assert info['probe_feedback'] == 0
    _, _, _, info = env.step(np.array([2]))
    assert info['probe_feedback'] == 1


def test_terminal_failures_are_not_hidden():
    e = episode()
    e['events'] = [[6.99, 'client', 6, True, False]]
    env = Replay(e, CONFIG)
    env.step(np.array([2]))
    _, _, done, info = env.step(np.array([2]))
    assert done and info['probe_feedback'] == 1 and info['success'] == 0


def test_learning_updates_values():
    q, visits = np.zeros((81, 3)), np.zeros((81, 3), dtype=int)
    episode_run(episode(), CONFIG, 'q', q, rng=np.random.default_rng(43), epsilon=1,
                learn=True, visits=visits)
    assert visits.sum() > 0 and np.isfinite(q).all() and np.any(q != 0)
