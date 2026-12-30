"""Linux process costs for the recorded 180 s traces. No live traffic."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import resource
import sys
import time

import numpy as np

from evaluate import DATA, MODELS, PROTOCOLS, RESULTS, read, recompute_scores
from qlearning.q_policy_v2 import ReplayV2, choose


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('policy', choices=['no_limit', 'q_frozen'])
    args = parser.parse_args()
    if not sys.platform.startswith('linux'):
        raise SystemExit('Linux is required for the reported RSS unit.')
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
                          max_rss_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024, 1),
                          completed=dict(done))))


if __name__ == '__main__':
    main()
