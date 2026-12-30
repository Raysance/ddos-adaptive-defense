"""Passive TShark -> MLP -> Q -> timed nftables sets in the isolated server."""
import argparse
from collections import defaultdict, deque
import json
import os
import select
import signal
import subprocess
import time

import numpy as np

from evaluate import MODELS, PROTOCOLS, predict, read
from extract_sample import FIELDS, WINDOW, decoder, observe
from guard import decisions, live_rules, log_to_redis, require_server, update
from mlp_common import SERVER, UDP_PORT
from qlearning.q_policy_v2 import encode
from qlearning.q_replay import SlidingQuota


class Controller:
    """Estimate residual service time using the same one-second budget as replay."""
    def __init__(self, protocol, config):
        self.name, self.config = protocol, config
        self.table = np.load(MODELS / 'q' / protocol / 'policy.npy', allow_pickle=False)
        self.previous = {}
        self.quotas = defaultdict(SlidingQuota)
        self.free = 0.

    def decide(self, end, rows, events):
        if end > WINDOW:
            for t, ip, weight in sorted(events, key=lambda v: v[0]):
                if WINDOW - 1 <= t < WINDOW:
                    at = end - WINDOW + t
                    limit = self.config['limits'][self.previous.get(ip, 1)]
                    if self.quotas[ip].admit(at, weight, limit):
                        finish = max(at, self.free) + weight / self.config['capacity']
                        if finish <= at + 1:
                            self.free = finish
        load = max(0., min(1., self.free - end))
        ips = [r['ip'] for r in rows]
        scores = predict(rows, self.name) if rows else []
        actions = [int(self.table[encode(s, load, self.previous.get(ip, 1))])
                   for ip, s in zip(ips, scores)]
        self.previous = dict(zip(ips, actions))
        for ip in set(self.quotas) - self.previous.keys():
            del self.quotas[ip]
        return decisions(ips, scores, actions)


def windows(seconds, port=80):
    fields = (*FIELDS, 'http.request.method', 'tcp.stream')
    filt = f'ip and host {SERVER} and (tcp port {port} or udp port {UDP_PORT})'
    cmd = decoder(['-l', '-p', '-Q', '-i', 'eth0', '-f', filt], fields)
    frames, pending = deque(), b''
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=0)
    try:
        start, clock = time.time(), time.monotonic()
        print('Listening on d9-server/eth0', flush=True)
        for end in range(int(WINDOW), seconds + 1):
            # A short read delay lets the decoder flush complete frames. The
            # decision still excludes packets timestamped at or after the edge.
            deadline = clock + end + .4
            while time.monotonic() < deadline:
                if not select.select([proc.stdout], [], [], max(0., deadline - time.monotonic()))[0]:
                    break
                chunk = os.read(proc.stdout.fileno(), 65536)
                if not chunk:
                    raise RuntimeError('TShark stopped before the end of the check')
                lines = (pending + chunk).split(b'\n')
                pending = lines.pop()
                for line in lines:
                    cells = line.decode().split('\t')
                    if len(cells) == len(fields) and cells[0] and cells[1] and cells[2]:
                        frames.append((float(cells[0]), dict(zip(fields, cells))))
            left = start + end - WINDOW
            while frames and frames[0][0] < left - 2:
                frames.popleft()
            visible = [p for t, p in frames if t < start + end]
            requests = [dict(ip=p['ip.src'], time=float(p['frame.time_epoch']),
                             connection=p['tcp.stream']) for p in visible
                        if p['ip.dst'] == SERVER and p['http.request.method']]
            meta = dict(episode='live', protocols=PROTOCOLS, start=left, duration=int(WINDOW))
            events = defaultdict(list)
            rows, _ = observe(meta, visible, requests, http_port=port, events=events)
            yield end, rows, events
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        proc.stdout.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, default=60)
    parser.add_argument('--redis-socket', help='Write decision batches to a local Redis socket')
    args = parser.parse_args()
    if not 5 <= args.seconds <= 3600:
        parser.error('Choose a duration between 5 and 3600 seconds')
    require_server()
    calibration = read(MODELS / 'q/selection.json')['calibration']
    policies = {p: Controller(p, calibration[p]) for p in PROTOCOLS}
    def stop(*_):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, stop)
    with live_rules():
        for t, rows, events in windows(args.seconds):
            result = {p: policies[p].decide(t, [r for r in rows if r['protocol'] == p], events[p])
                      for p in PROTOCOLS}
            entries = update(result, live=True)
            log_to_redis(args.redis_socket, 'live', t, result)
            print(json.dumps(dict(second=t, decisions=result, nft_verified=entries)), flush=True)


if __name__ == '__main__':
    main()
