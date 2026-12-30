"""Recompute the complete held-out evaluation locally. No network or training."""
import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np

from qlearning.q_policy_v2 import ReplayV2, choose, prior_table
from qlearning.q_policy_v4 import extract_policy, assert_policy
from qlearning.global_quota import GlobalQuotaReplay
from qlearning.q_replay import SlidingQuota, RISK_EDGES, level

ROOT = Path(__file__).resolve().parent
MODELS = ROOT / 'models'
DATA = ROOT / 'data'
RESULTS = ROOT / 'results'
PROTOCOLS = ('http', 'syn', 'udp')
COUNT = ('probe_attempts', 'probe_successes', 'normal_limited', 'normal_capacity_failed',
         'attack_units', 'attack_admitted_units', 'attack_served_units')
EXPECTED = {'http': (28.64, 52.94), 'syn': (69.29, 97.83), 'udp': (66.84, 73.16)}


def read(path):
    with (gzip.open(path, 'rt', encoding='utf8') if path.suffix == '.gz' else
          path.open(encoding='utf8')) as data:
        return json.load(data)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', newline='', encoding='utf8') as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def predict(rows, protocol):
    folder = MODELS / 'mlp' / protocol
    cfg = read(folder / 'config.json')
    with np.load(folder / 'weights.npz', allow_pickle=False) as net:
        x = np.array([[float('nan') if r[k] in ('', None) else float(r[k])
                       for k in cfg['features']] for r in rows])
        x = np.where(np.isfinite(x), x, net['impute'])
        x = (np.log1p(x) - net['mean']) / net['scale']
        for i in range(2):
            x = np.maximum(0, x @ net['W' + str(i)] + net['b' + str(i)])
        logits = (x @ net['W2'] + net['b2']).ravel()
        return 1 / (1 + np.exp(-np.clip(logits, -700, 700)))


def best_at_budget(scores, truth):
    # Each distinct threshold tests all tied samples together.
    fp = 0
    tp = 0
    for v in sorted(set(scores), reverse=True):
        group = truth[scores == v]
        if (fp + (~group).sum()) * 20 > (~truth).sum():
            break
        fp += (~group).sum()
        tp += group.sum()
    return round(float(100 * tp / truth.sum()), 2)


def classification():
    path = DATA / 'mlp' / 'features.csv'
    with path.open(encoding='utf8', newline='') as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 13193
    for kind in PROTOCOLS:
        cfg = read(MODELS / 'mlp' / kind / 'config.json')
        assert cfg['dataset_sha256'] == sha(path) and cfg['threshold'] == 0.5
        test = [r for r in rows if r['split'] == 'test' and r['protocol'] == kind]
        scores = predict(test, kind)
        truth = np.array([r['label'] == '1' for r in test])
        y = scores >= cfg['threshold']
        rate_col = {'http': 'request_rate', 'syn': 'syn_rate', 'udp': 'byte_rate'}[kind]
        rule = np.array([float(r[rate_col]) for r in test])
        recall, fpr = y[truth].mean(), y[~truth].mean()
        front = best_at_budget(rule, truth), best_at_budget(scores, truth)
        assert front == EXPECTED[kind], (kind, front)
        yield dict(protocol=kind, windows=len(truth), true_positive=int(y[truth].sum()),
                   attack_windows=int(truth.sum()), false_positive=int(y[~truth].sum()),
                   normal_windows=int((~truth).sum()), recall_pct=round(float(100*recall), 2),
                   false_positive_pct=round(float(100*fpr), 2), rule_recall_at_5pct=front[0],
                   mlp_recall_at_5pct=front[1])


def recompute_scores(traces):
    # Re-evaluate the frozen MLP before the queue replay. Training labels do not
    # appear in the input vector. The 180-second archive contains test only.
    data = DATA / 'long' / 'features.csv'
    assert sha(data) == traces['source_features_sha256']
    cache = {(e['protocol'], e['episode']): e for e in traces['episodes']}
    with data.open(encoding='utf8', newline='') as f:
        lines = list(csv.DictReader(f))
    assert len(lines) == 111768 and all(r['split'] == 'test' for r in lines)
    for kind in PROTOCOLS:
        rows = [r for r in lines if r['protocol'] == kind]
        tested = 0
        for r, score in zip(rows, predict(rows, kind)):
            group = cache[kind, r['episode']]['scores'][r['window_end']]
            assert abs(float(group[r['ip']]) - score) < 1e-8
            group[r['ip']] = float(score)
            tested += 1
        assert tested == sum(len(g) for (k, _), e in cache.items() if k == kind
                             for g in e['scores'].values())


def replay(episode, cal, policy, name, delays):
    """ReplayV2 maintains quotas. Audit service completion independently from admissions."""
    shared = name == 'global_quota'
    env = GlobalQuotaReplay(episode, cal) if shared else ReplayV2(episode, cal)
    pool = SlidingQuota()
    history = {ip: pool if shared else SlidingQuota() for ip in env.ips}
    done = burst_n = burst_ok = goodput = 0
    free = 5.
    while env.time < episode['duration']:
        if shared:
            actions = np.ones(len(env.ips), dtype=int)
        elif name == 'mlp_fixed':
            _, scores, active = env.observation()
            actions = np.ones(len(env.ips), dtype=int)
            actions[active] = [level(s, RISK_EDGES) for s in scores[active]]
        else:
            actions = choose(env, policy)[3]
        # The exact admitted-event sequence is reconstructed with independent histories.
        second = env.buckets[env.time]
        # Report a separate normal-demand slice. Never pass its ground truth to choose().
        surge = sum(v[2] for v in second if v[3]) > cal['normal_total_p95']
        for t, ip, weight, probe, is_attack in second:
            burst_n += int(surge and probe)
            tier = actions[env.position[ip]]
            if name == 'no_limit' or history[ip].admit(t, weight, env.config['limits'][tier]):
                end = max(free, t) + weight/cal['capacity']
                if end <= t + 1:
                    free = end
                    if is_attack:
                        done += weight
                    if probe:
                        delays.append(end - t)
                        goodput += weight
                        burst_ok += int(surge)
        env.step(actions, unlimited=name == 'no_limit')
        assert abs(env.server_free - free) < 1e-9
    assert goodput == env.stats['normal_served_units']
    return {k: int(env.stats[k]) for k in COUNT[:-1]} | {
        'attack_served_units': int(done), 'normal_served_units': int(goodput),
        'surge_attempts': burst_n, 'surge_completed': burst_ok}


def evaluate():
    path = DATA / 'long' / 'replay-inputs.json.gz'
    traces = read(path)
    selection_path = MODELS / 'q' / 'selection.json'
    assert sha(selection_path) == traces['frozen_selection_sha256']
    selection = read(selection_path)
    assert traces['calibration'] == selection['calibration']
    ref = {(r['protocol'], r['episode'], r['policy']): r
           for r in read(DATA / 'long' / 'episode-results.json.gz')}
    with (DATA / 'long' / 'balance.csv').open(encoding='utf8', newline='') as f:
        bal = {(r['protocol'], r['episode'], r['scenario']): r for r in csv.DictReader(f)}
    recompute_scores(traces)
    rows, totals = [], []
    for p in PROTOCOLS:
        folder = MODELS / 'q' / p
        active = np.load(folder / 'policy.npy', allow_pickle=False).astype(int)
        assert_policy(active)
        assert np.array_equal(extract_policy(np.load(folder / 'qtable.npy', allow_pickle=False)), active)
        old = np.arange(48) % 3
        strategies = {'no_limit': prior_table(), 'global_quota': None, 'mlp_fixed': None,
                      'risk_prior': prior_table(),
                      'one_stricter': np.clip(active + 1, 0, np.minimum(2, old + 1)),
                      'q_frozen': active, 'one_looser': np.clip(active - 1, np.maximum(old - 1, 0), 2)}
        sample = [e for e in traces['episodes'] if e['protocol'] == p]
        assert len(sample) == 18 and all(e['duration'] == 180 and e['split'] == 'test' for e in sample)
        for name, table in strategies.items():
            counts = Counter()
            delays = []
            for e in sample:
                c = replay(e, traces['calibration'][p], table, name, delays)
                assert c['probe_attempts'] == sum(c[k] for k in COUNT[1:4])
                assert 0 <= c['attack_served_units'] <= c['attack_admitted_units'] <= c['attack_units']
                if name in ('global_quota', 'mlp_fixed', 'risk_prior', 'q_frozen'):
                    archived = ref[p, e['episode'], name]
                    assert all(c[k] == archived[k] for k in COUNT[:-1])
                if name in ('one_stricter', 'one_looser', 'q_frozen'):
                    b = bal[p, e['episode'], 'scale_1.0' if name == 'q_frozen' else name]
                    assert [c[k] for k in COUNT[:4]] == [int(b[k]) for k in ('n','completed','limited','queue_failed')]
                counts.update(c)
                rows.append(dict(protocol=p, episode=e['episode'], policy=name, **c))
            n = counts['probe_attempts']
            a = counts['attack_units']
            assert len(delays) == counts['probe_successes']
            seconds = sum(e['duration'] - 5 for e in sample)
            t = dict(protocol=p, policy=name, **counts,
                     normal_completed_pct=round(100*counts['probe_successes']/n, 2),
                     attack_admitted_pct=round(100*counts['attack_admitted_units']/a, 2),
                     attack_served_pct=round(100*counts['attack_served_units']/a, 2),
                     normal_failure_pct=round(100*(n-counts['probe_successes'])/n, 2),
                     normal_goodput_units_s=round(counts['normal_served_units']/seconds, 2),
                     success_p95_ms=round(float(1000*np.percentile(delays, 95)), 2),
                     surge_completed_pct=round(100*counts['surge_completed']/counts['surge_attempts'], 2))
            print(p, name, t['normal_completed_pct'], t['attack_admitted_pct'], t['attack_served_pct'], flush=True)
            totals.append(t)
    return rows, totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path, help='Write tables to a new directory')
    parser.add_argument('--mlp-only', action='store_true')
    args = parser.parse_args()
    outputs = {'mlp.csv': list(classification())}
    for row in outputs['mlp.csv']:
        print(row, flush=True)
    if not args.mlp_only:
        outputs['episodes.csv'], outputs['policies.csv'] = evaluate()
    if args.export:
        args.export.mkdir(parents=True, exist_ok=False)
    for name, rows in outputs.items():
        if args.export:
            write(args.export / name, rows)
        else:
            with (RESULTS / name).open(encoding='utf8', newline='') as f:
                assert list(csv.DictReader(f)) == [{k: str(v) for k, v in r.items()} for r in rows]
    print('OK', ', '.join(outputs))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O to keep validation checks enabled.')
    main()
