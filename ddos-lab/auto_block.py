"""HTTP access-log monitor, confined to this lab's server namespace."""
from collections import defaultdict, deque
import ipaddress
import json
import math
from pathlib import Path
import subprocess
import sys
import time

NETWORK = ipaddress.ip_network('10.99.0.0/24')
LIMIT = 1000
WINDOW = 60


class Monitor:
    def __init__(self, block, limit=LIMIT):
        self.block = block
        self.limit = limit
        self.windows = defaultdict(deque)
        self.until = {}

    def consume(self, line):
        try:
            event = json.loads(line)
            address = ipaddress.ip_address(event['ip'])
            stamp = float(event['time'])
        except (KeyError, TypeError, ValueError, OverflowError):
            return
        if (address not in NETWORK or not math.isfinite(stamp)
                or address in (NETWORK.network_address, NETWORK.broadcast_address)
                or stamp < self.until.get(address, 0)):
            return
        queue = self.windows[address]
        while queue and queue[0] <= stamp - WINDOW:
            queue.popleft()
        queue.append(stamp)
        if len(queue) >= self.limit:
            self.block(str(address))
            self.until[address] = stamp + WINDOW
            queue.clear()


def enforce(address):
    subprocess.run(['nft', '-f', '-'], check=True, text=True,
                   input=f'add element inet d9 blacklist {{ {address} timeout 60s }}\n')
    print(json.dumps({'ip': address, 'blocked_at': time.time(), 'timeout_s': WINDOW}), flush=True)


def watch(offset, limit):
    ns = subprocess.check_output(['ip', 'netns', 'identify'], text=True).strip()
    if ns != 'd9-server':
        raise SystemExit('Expected d9-server')
    monitor = Monitor(enforce, limit)
    log = Path(__file__).resolve().parent / 'run' / 'access.jsonl'
    with log.open('rb') as stream:
        stream.seek(offset)
        while True:
            start = stream.tell()
            line = stream.readline()
            if not line.endswith(b'\n'):
                stream.seek(start)
                time.sleep(.05)
                continue
            try:
                monitor.consume(line)
            except subprocess.CalledProcessError as error:
                print(error, file=sys.stderr, flush=True)
                stream.seek(start)
                time.sleep(1)


if __name__ == '__main__':
    watch(int(sys.argv[1]), int(sys.argv[2]))
