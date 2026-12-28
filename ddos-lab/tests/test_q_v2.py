import copy
import itertools
import numpy as np
from qlearning.q_policy_v2 import (ReplayV2, assert_policy, encode, extract_policy, prior_table,
                         step_outcomes, train_pass, run_episode)
from tests.test_q_replay import episode, CONFIG


def test_state_space_and_zero_prior():
    states = {encode(r, l, old) for r in (.1, .3, .6, .9) for l in (.1, .4, .7, .95)
              for old in range(3)}
    assert states == set(range(48))
    assert np.array_equal(extract_policy(np.zeros((48, 3))), prior_table())


def test_policy_is_monotone_without_editing_raw_values():
    q = np.random.default_rng(77).normal(size=(48, 3))
    before = q.copy()
    policy = extract_policy(q)
    assert_policy(policy)
    assert np.array_equal(q, before)


def test_policy_dynamic_program_matches_brute_force():
    q = np.random.default_rng(39).normal(size=(48, 3))
    policy = extract_policy(q)
    options = list(itertools.combinations_with_replacement((0, 1), 4))
    best = -float('inf')
    for rows in itertools.product(options, repeat=4):
        if all(rows[r][l] <= rows[r + 1][l] for r in range(3) for l in range(4)):
            best = max(best, sum(q[(r * 4 + l) * 3, rows[r][l]] for r in range(4) for l in range(4)))
    actual = sum(q[s, policy[s]] for s in range(0, 48, 3))
    assert abs(actual - best) < 1e-12


def test_fork_does_not_change_original_queue_or_quota():
    original = ReplayV2(episode(), CONFIG)
    branch = original.fork()
    step_outcomes(branch, np.array([0, 2]), 10.)
    assert original.time == 5 and original.server_free == 5
    assert original.stats['total_units'] == 0 and all(q.total == 0 for q in original.quotas)


def test_success_rate_is_not_a_state_input():
    env = ReplayV2(episode(), CONFIG)
    a = env.observation()[0]
    env.success = .1
    assert np.array_equal(a, env.observation()[0])


def test_reward_counts_every_request_equally():
    result, trace = run_episode(episode(), CONFIG, prior_table(), 10., record=True)
    expected = (2 * result['probe_successes'] - result['probe_attempts'] - .02 * result['changes']) / 10.
    assert abs(sum(r['reward'] for r in trace) - expected) < 1e-12
    assert sum(r['cohort_attempts'] for r in trace) == result['probe_attempts']


def test_labels_do_not_affect_learning_or_policy():
    e = episode()
    changed = copy.deepcopy(e)
    for event in changed['events']:
        event[4] = not event[4]
    outputs = []
    for source in (e, changed):
        q, visits = np.zeros((48, 3)), np.zeros((48, 3), dtype=int)
        train_pass([source], CONFIG, q, prior_table(), visits, 10., np.random.default_rng(19), .7)
        outputs.append((q, visits))
    assert np.array_equal(outputs[0][0], outputs[1][0])
    assert np.array_equal(outputs[0][1], outputs[1][1])


def test_only_focal_cells_updated_and_all_candidates_paired():
    e = episode()
    e['duration'] = 6
    q, visits = np.zeros((48, 3)), np.zeros((48, 3), dtype=int)
    train_pass([e], CONFIG, q, prior_table(), visits, 10., np.random.default_rng(19), .7)
    assert (visits.sum(axis=1) > 0).sum() == 1
    assert np.array_equal(visits.sum(axis=0), [1, 1, 1])  # Previous quota starts medium.
