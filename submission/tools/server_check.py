"""A paired, low-rate service check inside the isolated two-node lab."""
from contextlib import redirect_stdout
import csv
import io
import json
import os
from pathlib import Path
import select
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / '02_基础防御'))
import labctl as lab
from check_blacklist import probe

SERVER = 'd9-server'
N = 8


def snapshot():
    ticks = list(map(int, Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    mem = {s.split(':')[0]: int(s.split()[1]) for s in Path('/proc/meminfo').read_text().splitlines()
           if s.startswith(('MemTotal:', 'MemAvailable:'))}
    return dict(time=time.monotonic(), total=sum(ticks), idle=ticks[3]+ticks[4],
                used_mib=(mem['MemTotal']-mem['MemAvailable']) / 1024)


def server_pss():
    """Proportional resident pages of all processes in the server namespace."""
    kib = 0
    for pid in lab.run(['ip', 'netns', 'pids', SERVER]).stdout.split():
        try:
            text = Path('/proc', pid, 'smaps_rollup').read_text()
            kib += int(next(line.split()[1] for line in text.splitlines() if line.startswith('Pss:')))
        except (FileNotFoundError, ProcessLookupError):
            continue
    if kib <= 0:
        raise RuntimeError('Missing server memory sample')
    return kib/1024


def child(script, *args):
    return subprocess.Popen(['ip', 'netns', 'exec', SERVER, sys.executable, '-B',
                             str(ROOT / script), *args], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True)


def first_line(proc):
    if not select.select([proc.stdout], [], [], 15)[0]:
        raise TimeoutError('Monitor did not start')
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError('Monitor exited early')
    return line.strip()


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
    try:
        text, _ = proc.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        raise
    if proc.returncode:
        raise RuntimeError('Monitor did not exit cleanly')
    return text


def check_response():
    # Positive control only. Exercise the actual expiring set with one stored
    # strict decision, explicitly mapped to the health client. No PCAP is sent.
    from guard import decisions, live_rules, update
    batch = ROOT.parent / '04_实验证据/monitor/capture.jsonl'
    first = json.loads(batch.read_text().splitlines()[0])
    item = next(d for d in first['decisions']['syn'] if d['block'])
    rows = dict(http=[], syn=decisions([lab.HOSTS['client']], [item['risk']], [item['tier']]), udp=[])
    with live_rules():
        count = update(rows, live=True)
        if count != 1:
            raise RuntimeError('Expected a single positive control')
        print(json.dumps(dict(source='archived_decision', original=item, test=rows['syn'][0])), flush=True)
        if select.select([sys.stdin], [], [], 10)[0]:
            sys.stdin.readline()
        print(lab.run(['nft', '-j', 'list', 'table', 'inet', 'd9_decisions']).stdout)


def expiry_test():
    before = probe()
    proc = child('server_check.py', '--response-in-server')
    try:
        control = json.loads(first_line(proc))
        blocked = probe()
        time.sleep(2)
        restored = probe()
        data, _ = proc.communicate(input='done\n', timeout=5)
        if proc.returncode:
            raise RuntimeError('Response check did not finish')
        state = json.loads(data)['nftables']
        dropped = sum(e['counter']['packets'] for item in state if 'rule' in item
                      for e in item['rule']['expr'] if 'counter' in e)
        expired = all(not item['set'].get('elem') for item in state if 'set' in item)
        if not (before.stdout == restored.stdout == '200' and blocked.returncode == 28
                and dropped >= 1 and expired):
            raise RuntimeError('Unexpected timeout or recovery')
        return dict(**control, before=before.stdout, blocked_curl_exit=blocked.returncode,
                    restored=restored.stdout, dropped=dropped, expired=expired)
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)


def measure(protected):
    with redirect_stdout(io.StringIO()):
        lab.up(protected=protected)
    guard = None
    try:
        if any(lab.run(['ip', 'route', 'show', 'default'], ns=n).stdout for n in lab.NAMES):
            raise RuntimeError('Unexpected default route')
        profile = (lab.RUN / 'profile').read_text()
        armed = lab.run(['nft','list','table','inet','d9'], ns=SERVER, check=False).returncode == 0
        if armed != protected or profile != ('medium' if protected else 'control'):
            raise RuntimeError('Unexpected project configuration')
        if protected:
            guard = child('live_guard.py', '--seconds', '40')
            if 'Listening' not in first_line(guard):
                raise RuntimeError('Monitor not ready')
        time.sleep(6)
        points = [snapshot()]
        samples = []
        for _ in range(N):
            result = probe()
            pss = server_pss()
            samples.append(dict(http=result.stdout, pss_mib=pss))
            time.sleep(max(0., points[-1]['time']+1-time.monotonic()))
            points.append(snapshot())
        if protected:
            text = stop(guard)
            guard = None
            live = [json.loads(line) for line in text.splitlines()]
            if not (len(live) >= N and all(r['nft_verified'] == 0 for r in live)
                    and any(r['decisions']['http'] and r['decisions']['syn'] for r in live)):
                raise RuntimeError('Incomplete live decision trace')
        total = points[-1]['total'] - points[0]['total']
        idle = points[-1]['idle'] - points[0]['idle']
        record = dict(mode='protected' if protected else 'control', profile=profile,
                      successful=sum(s['http']=='200' for s in samples),
                      vm_cpu_pct=100*(total-idle)/total,
                      vm_used_mib=statistics.median(p['used_mib'] for p in points[1:]),
                      server_pss_mib=statistics.median(s['pss_mib'] for s in samples),
                      snapshots=points, requests=samples)
        if protected:
            record['live'] = live
            record['response_test'] = expiry_test()
        return record
    finally:
        with redirect_stdout(io.StringIO()):
            lab.down()


def main():
    if os.geteuid() or not sys.platform.startswith('linux'):
        raise SystemExit('Run with sudo on the Ubuntu lab VM.')
    if sys.argv[1:] == ['--response-in-server']:
        check_response()
        return
    if len(sys.argv) != 2 or lab.owned() or set(lab.NAMES) & lab.existing():
        raise SystemExit('Stop the lab first. Usage: sudo python3 -B server_check.py NEW.json')
    with Path(sys.argv[1]).open('x') as out:
        print('Live VM  |  1 GET /health per second  |  8 seconds per condition')
        print('Mode           HTTP 200    VM CPU    VM used MiB     Server PSS MiB')
        rows = []
        for flag in (False, True):
            record = measure(flag)
            rows.append(record)
            print(f"{record['mode']:<14} {record['successful']:>3}/{N}   {record['vm_cpu_pct']:7.2f}%"
                  f" {record['vm_used_mib']:13.1f} {record['server_pss_mib']:18.1f}", flush=True)
        json.dump(rows, out, indent=2)
        print(file=out)
    print('Stored SYN decision -> test client: 200 / timeout / 200 after expiry')
    print()
    print('Recorded mixed & single-protocol traffic  |  normal failures (%)')
    print('Protocol        No limit       MLP + Q')
    with (ROOT / 'results/policies.csv').open() as f:
        results = {(r['protocol'], r['policy']):r for r in csv.DictReader(f)}
    for p in ('http','syn','udp'):
        def failure(mode):
            r = results[(p, mode)]
            return 100 * (1 - int(r['probe_successes']) / int(r['probe_attempts']))
        print(f"{p.upper():<9} {failure('no_limit'):14.2f} {failure('q_frozen'):13.2f}")


if __name__ == '__main__':
    main()
