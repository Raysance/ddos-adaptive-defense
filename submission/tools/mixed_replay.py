"""Run a recorded mixed trace through MLP and Q, without sending any packets.

With --nft-check, verify high-risk strict decisions against a temporary nftables
table inside a new, disconnected network namespace. This separate integration
test never changes the queue, the score or the host's firewall.
"""
import argparse
from collections import Counter
import ipaddress
import json
import subprocess
import time

import numpy as np

from evaluate import DATA, MODELS, PROTOCOLS, ROOT, predict, read
from extract_sample import extract_episode
from qlearning.q_policy_v2 import ReplayV2, choose, RISK_EDGES

MATCH = {'http': 'tcp dport 8081', 'syn': 'tcp flags & (syn|ack) == syn',
         'udp': 'udp dport 9998'}


def isolated_check(blocks):
    # Only fixed protocol names and verified test LAN addresses enter the batch.
    rules = ['add table inet d9verify',
             'add chain inet d9verify input { type filter hook input priority 0; policy accept; }']
    expected = {}
    for p in PROTOCOLS:
        addrs = sorted({ipaddress.IPv4Address(addr) for addr in blocks[p]})
        if any(a not in ipaddress.IPv4Network('10.99.0.0/24') for a in addrs):
            raise ValueError('Address outside the recorded lab')
        expected[p] = {str(a) for a in addrs}
        rules.append(f'add set inet d9verify deny_{p} {{ type ipv4_addr; }}')
        rules.append(f'add rule inet d9verify input {MATCH[p]} ip saddr @deny_{p} counter drop')
        if addrs:
            items = ', '.join(map(str, addrs))
            rules.append(f'add element inet d9verify deny_{p} {{ {items} }}')
    # Read only after the complete netlink batch commits.
    proc = subprocess.run(['sudo', '-n', 'unshare', '--net', '--', 'sh', '-ec',
                           'nft -f - && nft -j list table inet d9verify'],
                          input='\n'.join(rules) + '\n', text=True, capture_output=True)
    if proc.returncode:
        raise RuntimeError('Temporary namespace or nft failed: ' + proc.stderr.strip())
    objects = json.loads(proc.stdout)['nftables']
    actual = {o['set']['name'][5:]: set(o['set'].get('elem', []))
              for o in objects if 'set' in o}
    if actual != expected or sum('rule' in o for o in objects) != 3:
        raise RuntimeError('Unexpected nftables rule or address set')
    return sum(len(x) for x in actual.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--nft-check', action='store_true', help='Ubuntu only. Requires a valid sudo ticket.')
    parser.add_argument('--realtime', action='store_true', help='Wait one second between recorded decisions')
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
        line, blocks = [f'{t:>3}s  '], {}
        for p in PROTOCOLS:
            env = envs[p]
            _, scores, active, actions = choose(env, tables[p])
            count = Counter(actions[active])
            line.append(f'{count[0]:2}/{count[1]:2}/{count[2]:2}       ')
            blocks[p] = [ip for ip, s, a, on in zip(env.ips, scores, actions, active)
                         if on and a == 2 and s >= RISK_EDGES[-1]]
            env.step(actions)
        n = isolated_check(blocks) if args.nft_check else sum(map(len, blocks.values()))
        print(''.join(line) + str(n), flush=True)
        if args.realtime and t < e['duration'] - 1:
            time.sleep(1)
    print('OK. Recorded input only. No packets sent.')


if __name__ == '__main__':
    main()
