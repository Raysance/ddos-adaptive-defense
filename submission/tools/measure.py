"""Linux process costs for the recorded 180 s traces. No live traffic."""
import argparse
from collections import Counter
import csv
import json
import os
from pathlib import Path
import resource
from statistics import median
import subprocess
import sys
import time

import numpy as np

from evaluate import DATA, MODELS, PROTOCOLS, RESULTS, read, recompute_scores, sha
from qlearning.q_policy_v2 import ReplayV2, choose


def compare(path):
    """Run each policy in a new process so peak RSS never carries across trials."""
    modes = ('no_limit', 'q_frozen')
    metrics = ('cpu_s', 'elapsed_s', 'cpu_pct', 'max_rss_mib')
    rows = []
    trace = sha(DATA / 'long/replay-inputs.json.gz')
    env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    print('Ubuntu / replay   |   36 x 180 s   |   input SHA256 ' + trace[:12])
    print('Run   Policy       CPU (s)    Wall (s)    CPU (%)    Peak MiB')
    print('-' * 61)

    def show(label, name, r):
        print(f"{label:<5} {name:<10} {r['cpu_s']:9.3f} {r['elapsed_s']:11.3f}"
              f" {r['cpu_pct']:10.1f} {r['max_rss_mib']:11.1f}", flush=True)

    with path.open('x', encoding='utf8') as dest:
        for trial in range(1, 4):
            for name in (modes if trial % 2 else modes[::-1]):
                raw = subprocess.check_output([sys.executable, '-B', __file__, name],
                                              text=True, env=env)
                r = json.loads(raw)
                if r['policy'] != name:
                    raise RuntimeError('Unexpected policy')
                r.update(trial=trial, input_sha256=trace)
                rows.append(r)
                print(json.dumps(r), file=dest, flush=True)
                show(str(trial), name, r)
    if trace != sha(DATA / 'long/replay-inputs.json.gz'):
        raise RuntimeError('Replay input changed')
    print('-' * 61)
    for name in modes:
        show('Med.', name, {k: median(r[k] for r in rows if r['policy'] == name)
                            for k in metrics})
    print('Completed counts verified in all 6 runs. CPU: 100% = 1 core.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('policy', nargs='?', choices=['no_limit', 'q_frozen'])
    parser.add_argument('--paired', type=Path, help='Run three pairs and save to a new JSONL file')
    args = parser.parse_args()
    if bool(args.policy) == bool(args.paired):
        parser.error('Specify a single policy or --paired FILE')
    if not sys.platform.startswith('linux'):
        raise SystemExit('Linux is required for the reported RSS unit.')
    if args.paired:
        return compare(args.paired)
    active = args.policy == 'q_frozen'
    with (RESULTS / 'policies.csv').open(encoding='utf8') as f:
        expected = {r['protocol']: int(r['probe_successes']) for r in csv.DictReader(f)
                    if r['policy'] == args.policy}
    # Include loading the recorded event cache in both runs. Only the defended
    # process also loads the feature table, scores and applies the quota table.
    t0, cpu = time.perf_counter(), time.process_time()
    bundle = read(DATA / 'long/replay-inputs.json.gz')
    if active:
        recompute_scores(bundle)
    done = Counter()
    for p in PROTOCOLS:
        if active:
            policy = np.load(MODELS / 'q' / p / 'policy.npy', allow_pickle=False)
        for e in bundle['episodes']:
            if e['protocol'] != p:
                continue
            env = ReplayV2(e, bundle['calibration'][p])
            neutral = np.ones(len(env.ips), dtype=int)
            while env.time < e['duration']:
                actions = choose(env, policy)[3] if active else neutral
                env.step(actions, unlimited=not active)
            done[p] += env.stats['probe_successes']
    secs = time.process_time() - cpu
    elapsed = time.perf_counter() - t0
    if dict(done) != expected:
        raise RuntimeError('Replay results changed')
    print(json.dumps(dict(policy=args.policy, cpu_s=round(secs, 3), elapsed_s=round(elapsed, 3),
                          cpu_pct=round(100 * secs / elapsed, 2),
                          max_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024, 1),
                          completed=dict(done))))


if __name__ == '__main__':
    main()
