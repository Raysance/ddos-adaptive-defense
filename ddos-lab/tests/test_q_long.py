import math
from pathlib import Path
from collect_q_long import long_runtime_source
from evaluation.evaluate_q_long import intervals, transition_boundaries
from evaluation.evaluate_q_duration import simulate
from tests.test_q_replay import episode


def test_full_long_schedule_preserves_per_second_bound():
    original = (Path(__file__).resolve().parents[1] / 'mlp_common.py').read_text()
    source = long_runtime_source(original, 0)
    assert "PREFIX = 'd9l0-'" in source
    assert '10000 * max(1, math.ceil(duration / 30))' in source
    # Compile without importing OS/network dependent code.
    compile(source, 'long-runtime', 'exec')
    assert "if any(not 0 <= x <= 200 for x in a['rates']):" in source


def test_ten_second_bins_cover_every_control_step_once():
    bins = intervals()
    assert bins[0] == (5, 15) and bins[-1] == (175, 180)
    assert [s for low, high in bins for s in range(low, high)] == list(range(5, 180))


def test_long_replay_keeps_queue_and_quota_at_minute_boundaries():
    for boundary in (60, 120):
        e = episode()
        e.update(duration=180, events=[[boundary - .1, 'client', 9, True, False],
                                      [boundary, 'client', 9, True, False]],
                 scores={str(t): {'client': .1} for t in range(5, 181)})
        result, steps = simulate(e, {'capacity': 10., 'limits': [100., 100., 100.]}, 'fixed')
        assert len(steps) == 175 and result['normal_capacity_failed'] == 1
        assert next(s for s in steps if s['second'] == boundary)['normal_capacity_failed'] == 1
        result, steps = simulate(e, {'capacity': 100., 'limits': [10., 10., 10.]}, 'fixed')
        assert result['normal_limited'] == 1
        assert next(s for s in steps if s['second'] == boundary)['normal_limited'] == 1


def test_transition_dwell_filter_and_rounding():
    plan = {'duration': 180, 'actors': [{'role': 'attack', 'protocol': 'udp', 'mode_segments': [
        {'start': 0., 'end': 12.3, 'mode': 'steady'},
        {'start': 12.3, 'end': 24.3, 'mode': 'pulse'},
        {'start': 24.3, 'end': 25., 'mode': 'steady'},
        {'start': 25., 'end': 40., 'mode': 'pulse'}]}]}
    found = transition_boundaries(plan, 'udp')
    assert len(found) == 1 and found[0]['boundary'] == 12.3 and found[0]['anchor_second'] == 13
