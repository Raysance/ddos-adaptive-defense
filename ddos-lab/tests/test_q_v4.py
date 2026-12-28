import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from qlearning.q_policy_v4 import extract_policy, assert_policy, prior_table


def test_prior_and_raw_values_preserved():
    assert np.array_equal(extract_policy(np.zeros((48, 3))), prior_table())
    q = np.random.default_rng(57).normal(size=(48, 3))
    before = q.copy()
    assert_policy(extract_policy(q))
    assert np.array_equal(before, q)


def test_unchanged_observations_cannot_cycle():
    for seed in range(5):
        p = extract_policy(np.random.default_rng(seed).normal(size=(48, 3))).reshape(4, 4, 3)
        for r in range(4):
            for load in range(4):
                for old in range(3):
                    path = [old]
                    for _ in range(5):
                        path.append(int(p[r, load, path[-1]]))
                    assert path[-1] == path[-2]


def test_dynamic_program_matches_independent_integer_program():
    q = np.random.default_rng(91).normal(size=(48, 3))
    rows, low, high = [], [], []
    upper = np.ones(144)
    for state in range(48):
        row = np.zeros(144)
        row[state * 3:state * 3 + 3] = 1
        rows.append(row); low.append(1); high.append(1)
        for action in range(3):
            if abs(action - state % 3) > 1:
                upper[state * 3 + action] = 0
    def add_order(small, large):
        row = np.zeros(144)
        row[small * 3:small * 3 + 3] = (0, 1, 2)
        row[large * 3:large * 3 + 3] = (0, -1, -2)
        rows.append(row); low.append(-np.inf); high.append(0)
    for risk in range(4):
        for load in range(4):
            for old in range(3):
                state = (risk * 4 + load) * 3 + old
                if risk < 3: add_order(state, state + 12)
                if load < 3: add_order(state, state + 3)
                if old < 2: add_order(state, state + 1)
    result = milp(-q.reshape(-1), integrality=np.ones(144), bounds=Bounds(0, upper),
                  constraints=LinearConstraint(np.array(rows), low, high), options={'mip_rel_gap': 0})
    assert result.success
    policy = extract_policy(q)
    assert abs(q[np.arange(48), policy].sum() + result.fun) < 1e-8
