"""Run a recorded mixed trace through MLP and Q, without sending any packets.

With --nft-check, verify high-risk strict decisions against a temporary nftables
table inside a new, disconnected network namespace. This separate integration
test never changes the queue, the score or the host's firewall.
"""
import argparse
from collections import Counter
import json
import time

import numpy as np

from evaluate import DATA, MODELS, PROTOCOLS, ROOT, predict, read
from extract_sample import extract_episode
from qlearning.q_policy_v2 import ReplayV2, choose
from guard import decisions, log_to_redis, update


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--nft-check', action='store_true', help='Ubuntu only. Requires a valid sudo ticket.')
    parser.add_argument('--realtime', action='store_true', help='Wait one second between recorded decisions')
    parser.add_argument('--redis-socket', help='Log decision batches to local Redis')
    args = parser.parse_args()
    captured, meta = extract_episode(ROOT.parent / '04_实验证据/mixed')
    print(json.dumps(meta))
    bundle = read(DATA / 'train/replay-inputs.json.gz')
    envs, tables = {}, {}
    for p in PROTOCOLS:
        e, = [x for x in bundle['episodes'] if x['protocol'] == p and x['episode'] == meta['episode']]
        rows = [r for r in captured if r['protocol'] == p]
        scores = {}
        for row, score in zip(rows, predict(rows, p)):
            t, ip = str(row['window_end']), row['ip']
            if abs(e['scores'][t][ip] - score) > 1e-8:
                raise ValueError('Risk score differs from the recorded value')
            scores.setdefault(t, {})[ip] = float(score)
        if sum(len(s) for s in e['scores'].values()) != len(rows):
            raise ValueError('Missing observations')
        e['scores'] = scores
        # Decisions need only event time, observed source and units. Do not expose
        # the dataset's event labels even to the live demonstration queue.
        e['events'] = [list(v[:3]) + [False, False] for v in e['events']]
        envs[p] = ReplayV2(e, bundle['calibration'][p])
        tables[p] = np.load(MODELS / 'q' / p / 'policy.npy', allow_pickle=False)
    print('Time  HTTP (L/M/S)   SYN (L/M/S)    UDP (L/M/S)    ' +
          ('nft entries verified' if args.nft_check else 'high-risk strict decisions'))
    for t in range(5, e['duration']):
        line, rows = [f'{t:>3}s  '], {}
        for p in PROTOCOLS:
            env = envs[p]
            _, scores, active, actions = choose(env, tables[p])
            count = Counter(actions[active])
            line.append(f'{count[0]:2}/{count[1]:2}/{count[2]:2}       ')
            ips = [ip for ip, on in zip(env.ips, active) if on]
            rows[p] = decisions(ips, scores[active], actions[active])
            env.step(actions)
        n = (update(rows) if args.nft_check else
             sum(d['block'] for group in rows.values() for d in group))
        log_to_redis(args.redis_socket, 'capture', t, rows)
        print(''.join(line) + str(n), flush=True)
        if args.realtime and t < e['duration'] - 1:
            time.sleep(1)
    print('OK. Recorded input only. No packets sent.')


if __name__ == '__main__':
    main()
