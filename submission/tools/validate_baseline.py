"""Select an ordered risk rule with validation data. Measure end-of-run queue drain."""
import argparse
import csv
from pathlib import Path
from statistics import median

import numpy as np

from evaluate import DATA, MODELS, PROTOCOLS, RESULTS, read, sha, write
from qlearning.q_policy_v2 import ReplayV2, choose, prior_table

# Use the very same risk grid as Q. Prefer the original rule if scores tie.
PAIRS = ((.25, .75), (.25, .5), (.5, .75))


def rule(lo, hi):
    out = []
    for risk in (0., .25, .5, .75):
        target = int(risk >= lo) + int(risk >= hi)
        for _ in range(4):
            for old in range(3):
                out.append(max(old - 1, min(old + 1, target)))
    return np.asarray(out, dtype=int)


def score(cases, config, policy):
    n = done = 0
    tails = []
    for case in cases:
        env = ReplayV2(case, config)
        neutral = np.ones(len(env.ips), dtype=int)
        while env.time < case['duration']:
            actions = neutral if policy is None else choose(env, policy)[3]
            env.step(actions, unlimited=policy is None)
        n += env.stats['probe_attempts']
        done += env.stats['probe_successes']
        # No additional arrivals after the common end time. Empty queues contribute zero.
        tails.append(1000 * max(0., env.server_free - case['duration']))
    return dict(completed=done, attempts=n, completion_pct=round(100*done/n, 2),
                median_drain_ms=round(median(tails), 2))


def compare():
    path = DATA / 'train/replay-inputs.json.gz'
    assert sha(path) == read(MODELS / 'q/selection.json')['source_cache_sha256']
    assert np.array_equal(rule(*PAIRS[0]), prior_table())
    training = read(path)
    selected, scores = {}, {}
    for p in PROTOCOLS:
        cases = [e for e in training['episodes'] if e['protocol'] == p and e['split'] == 'validation']
        assert len(cases) == 6
        scores[p] = [score(cases, training['calibration'][p], rule(*pair))['completed']
                     for pair in PAIRS]
        selected[p] = PAIRS[int(np.argmax(scores[p]))]
    # All cutoffs are frozen before opening the long test set.
    test = read(DATA / 'long/replay-inputs.json.gz')
    assert test['calibration'] == training['calibration']
    with (RESULTS / 'policies.csv').open() as f:
        reference = {(r['protocol'], r['policy']): int(r['probe_successes'])
                     for r in csv.DictReader(f)}
    for p in PROTOCOLS:
        cases = [e for e in test['episodes'] if e['protocol'] == p]
        assert len(cases) == 18 and all(e['split'] == 'test' and e['duration'] == 180 for e in cases)
        q = np.load(MODELS / 'q' / p / 'policy.npy', allow_pickle=False)
        for name, policy in [('no_limit', None), ('risk_prior', prior_table()),
                             ('validation_rule', rule(*selected[p])), ('q_frozen', q)]:
            row = score(cases, test['calibration'][p], policy)
            if name != 'validation_rule':
                assert row['completed'] == reference[p, name]
            lo, hi = selected[p] if name == 'validation_rule' else (PAIRS[0] if name == 'risk_prior' else ('',''))
            yield dict(protocol=p, policy=name, low=lo, high=hi,
                       validation_completed='|'.join(map(str, scores[p])) if name == 'validation_rule' else '',
                       **row)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path)
    args = parser.parse_args()
    data = list(compare())
    if args.export:
        if args.export.exists():
            raise FileExistsError(args.export)
        write(args.export, data)
    else:
        with (RESULTS / 'validation.csv').open() as f:
            assert list(csv.DictReader(f)) == [{k: str(v) for k, v in r.items()} for r in data]
        print('OK: validation cutoffs, test outcomes and queue drain.')
