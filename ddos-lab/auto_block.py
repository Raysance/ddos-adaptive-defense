"""HTTP access-log monitor, confined to this lab's server namespace.

The default invocation watches `run/access.jsonl` in d9-server (or the
positional OFFSET LIMIT used by labctl.py) and adds clients to the d9
blacklist. With flags it can watch the CDN edge log and block in the edge
namespace instead; every flag defaults to the original server-namespace mode.
"""
import argparse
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
    def __init__(self, block, limit=LIMIT, window=WINDOW):
        self.block = block
        self.limit = limit
        self.window = window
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
        while queue and queue[0] <= stamp - self.window:
            queue.popleft()
        queue.append(stamp)
        if len(queue) >= self.limit:
            self.block(str(address))
            self.until[address] = stamp + self.window
            queue.clear()


def enforce(address, *, table='inet d9', set_name='blacklist', timeout=WINDOW):
    subprocess.run(['nft', '-f', '-'], check=True, text=True,
                   input=f'add element {table} {set_name} {{ {address} timeout {timeout}s }}\n')
    print(json.dumps({'ip': address, 'blocked_at': time.time(), 'timeout_s': timeout}), flush=True)


def watch(offset, limit, *, log=None, namespace='d9-server', table='inet d9',
          set_name='blacklist', timeout=WINDOW, window=WINDOW):
    ns = subprocess.check_output(['ip', 'netns', 'identify'], text=True).strip()
    if ns != namespace:
        raise SystemExit(f'Expected {namespace}')
    monitor = Monitor(
        lambda address: enforce(address, table=table, set_name=set_name, timeout=timeout),
        limit, window,
    )
    log = Path(log) if log else Path(__file__).resolve().parent / 'run' / 'access.jsonl'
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


def main(argv):
    if argv and not argv[0].startswith('-'):
        if len(argv) != 2:
            raise SystemExit('用法: auto_block.py OFFSET LIMIT 或 auto_block.py --offset N ...')
        watch(int(argv[0]), int(argv[1]))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offset', type=int, required=True)
    parser.add_argument('--limit', type=int, default=LIMIT)
    parser.add_argument('--window', type=int, default=WINDOW)
    parser.add_argument('--timeout', type=int, default=WINDOW)
    parser.add_argument('--log', type=Path)
    parser.add_argument('--namespace', default='d9-server')
    parser.add_argument('--table', default='inet d9')
    parser.add_argument('--set', dest='set_name', default='blacklist')
    a = parser.parse_args(argv)
    watch(a.offset, a.limit, log=a.log, namespace=a.namespace, table=a.table,
          set_name=a.set_name, timeout=a.timeout, window=a.window)


if __name__ == '__main__':
    main(sys.argv[1:])
