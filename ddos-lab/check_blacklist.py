"""Check automatic blocking with a few ordinary HTTP health probes on a fresh lab."""
import json
import os
import signal
import subprocess
import time
from pathlib import Path

import auto_block
import labctl as lab


def probe():
    return lab.run(['curl', '--noproxy', '*', '-sS', '-o', '/dev/null', '-w', '%{http_code}',
                    '--max-time', '2', 'http://10.99.0.30/health'], ns='d9-client', check=False)


def snapshot(out, stage):
    text = lab.run(['top', '-b', '-n', '2', '-d', '1', '-w', '120']).stdout
    (out / (stage + '.txt')).write_text('top - ' + text.split('top - ')[-1].split('  PID')[0])
    print(stage, (out / (stage + '.txt')).read_text(), flush=True)


def main():
    if os.geteuid() or set(lab.NAMES) & lab.existing() or lab.owned():
        raise SystemExit('Requires sudo and a stopped d9 lab.')
    out = lab.RESULTS / ('blacklist-' + str(time.time_ns()))
    out.mkdir(parents=True)
    print(out, flush=True)
    # The startup status check counts once. Only this test process overrides the limit.
    auto_block.LIMIT = 3
    lab.up()
    try:
        for stage in ['before', 'blocked', 'restored']:
            cap = subprocess.Popen(['ip', 'netns', 'exec', 'd9-server', 'tcpdump', '-n', '-U', '--immediate-mode',
                                    '-i', 'eth0', '-w', str(out / (stage + '.pcap')),
                                    'tcp port 80'], stderr=subprocess.PIPE, text=True)
            try:
                while 'listening on' not in cap.stderr.readline():
                    if cap.poll() is not None:
                        raise RuntimeError('capture failed')
                result = probe()
                time.sleep(1.1)
            finally:
                cap.send_signal(signal.SIGINT)
                cap.wait(timeout=5)
            # A valid HTTP response must survive capture buffering, too.
            capture = out / (stage + '.pcap')
            if capture.stat().st_size <= 24:
                raise RuntimeError(f'{stage}: capture contains only a pcap header')
            summary = lab.run(['tcpdump', '-nn', '-tt', '-r', capture]).stdout
            (out / (stage + '-packets.txt')).write_text(summary)
            if stage != 'blocked' and 'HTTP/1.1 200' not in summary:
                raise RuntimeError(f'{stage}: no HTTP 200 captured')
            state = lab.run(['nft', 'list', 'set', 'inet', 'd9', 'blacklist'], ns='d9-server').stdout
            counter = json.loads(lab.run(['nft', '-j', 'list', 'counter', 'inet', 'd9',
                                          'blacklisted'], ns='d9-server').stdout)
            drops = next(x['counter']['packets'] for x in counter['nftables'] if 'counter' in x)
            print(stage, 'HTTP', result.stdout, 'curl exit', result.returncode, 'drops', drops, state, flush=True)
            (out / (stage + '-nft.txt')).write_text(state + f'HTTP={result.stdout} curl_exit={result.returncode} drops={drops}\n')
            if stage == 'blocked':
                assert result.returncode == 28 and drops > 0 and '10.99.0.10' in state
            else:
                assert result.returncode == 0 and result.stdout == '200' and '10.99.0.10' not in state
            snapshot(out, stage)
            if stage == 'before':
                assert probe().stdout == '200'
                time.sleep(.5)
            elif stage == 'blocked':
                print('Waiting for the actual 60 s nftables expiry', flush=True)
                time.sleep(61)
    finally:
        lab.down()


if __name__ == '__main__':
    main()
