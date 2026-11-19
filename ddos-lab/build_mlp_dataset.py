"""Create real, repeatable traffic episodes in a dedicated, unrouted namespace network."""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import random
import shutil
import signal
import subprocess
import threading
import time
import psutil
from mlp_common import BASE, PYTHON, PREFIX, SERVER, POOLS, check_plan, dns_query, dns_response

NAMES = [PREFIX + k for k in ('switch', 'normal', 'attack', 'server', 'reflector')]
OWN = BASE / 'run' / 'mlp-network-owned.json'


def command(args, role=None, **kwargs):
    if role:
        args = ['ip', 'netns', 'exec', PREFIX + role, *map(str, args)]
    return subprocess.run(list(map(str, args)), text=True, capture_output=True, check=True, **kwargs)


def net_down():
    if not OWN.exists():
        return
    if json.loads(OWN.read_text()) != NAMES:
        raise RuntimeError('Unexpected network ownership record')
    existing = {s.split()[0] for s in command(['ip', 'netns', 'list']).stdout.splitlines()}
    for ns in reversed(NAMES):
        if ns not in existing:
            continue
        pids = command(['ip', 'netns', 'pids', ns]).stdout.split()
        for pid in pids:
            try:
                os.kill(int(pid), signal.SIGTERM)
            except ProcessLookupError:
                pass
        time.sleep(.1)
        for pid in command(['ip', 'netns', 'pids', ns]).stdout.split():
            try:
                os.kill(int(pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
        command(['ip', 'netns', 'del', ns])
    OWN.unlink()


def net_up():
    existing = {s.split()[0] for s in command(['ip', 'netns', 'list']).stdout.splitlines()}
    if existing.intersection(NAMES):
        raise RuntimeError('d9m network already exists; refusing to interrupt a running experiment')
    OWN.parent.mkdir(exist_ok=True)
    OWN.write_text(json.dumps(NAMES))
    for ns in NAMES:
        command(['ip', 'netns', 'add', ns])
        command(['sysctl', '-qw', 'net.ipv6.conf.all.disable_ipv6=1'], ns.removeprefix(PREFIX))
        command(['ip', 'link', 'set', 'lo', 'up'], ns.removeprefix(PREFIX))
    command(['ip', 'link', 'add', 'br0', 'type', 'bridge'], 'switch')
    command(['ip', 'link', 'set', 'br0', 'up'], 'switch')
    for i, (role, host) in enumerate([('normal', 10), ('attack', 20), ('server', 30), ('reflector', 200)]):
        peer = f'p{i}'
        command(['ip', 'link', 'add', peer, 'type', 'veth', 'peer', 'name', 'host'], 'switch')
        command(['ip', 'link', 'set', 'host', 'netns', PREFIX + role], 'switch')
        command(['ip', 'link', 'set', 'host', 'name', 'eth0'], role)
        command(['ip', 'addr', 'add', f'10.99.0.{host}/24', 'dev', 'eth0'], role)
        command(['ip', 'link', 'set', 'eth0', 'up'], role)
        command(['ip', 'link', 'set', peer, 'master', 'br0'], 'switch')
        command(['ip', 'link', 'set', peer, 'up'], 'switch')
        addresses = ([ip for k in ('normal_http', 'normal_syn', 'normal_udp') for ip in POOLS[k]]
                     if role == 'normal' else POOLS['attack_http'] + POOLS['attack_syn']
                     if role == 'attack' else POOLS['attack_udp'] if role == 'reflector' else [])
        for ip in addresses:
            command(['ip', 'addr', 'add', ip + '/32', 'dev', 'eth0'], role)
        if command(['ip', 'route', 'show', 'default'], role).stdout.strip():
            raise RuntimeError('Unexpected external route')
    # Raw spoofed SYNs must not be reset by the attack host's ordinary TCP stack.
    command(['nft', '-f', '-'], 'attack', input='''table inet mlp_owned {
 chain out { type filter hook output priority 0; policy accept;
 ip saddr 10.99.0.128/27 ip daddr 10.99.0.30 tcp dport 8081 tcp flags & rst == rst drop
 }
}\n''')


def normal_actors(protocols, seed, duration):
    rng = random.Random(seed)
    actors = []
    for protocol in protocols:
        ips = rng.sample(POOLS['normal_' + protocol], 4)
        for i, ip in enumerate(ips):
            low, high = {'http': [(1, 3), (2, 6), (4, 10), (9, 22)],
                         'syn': [(.5, 2), (1, 3), (2, 6), (6, 15)],
                         'udp': [(1, 3), (2, 7), (5, 15), (12, 30)]}[protocol][i]
            mean = rng.uniform(low, high)
            rates = []
            gain = 1.0
            for j in range(int(duration * 4)):
                if j % 4 == 0:
                    gain = min(3, max(.15, rng.lognormvariate(-.12, .55)))
                rates.append(min(100, mean * gain))
            actors.append({'role': 'normal', 'protocol': protocol, 'ip': ip,
                           'rates': rates, 'seed': rng.randrange(2**31),
                           'reuse': [2, rng.randint(12, 40)],
                           'sizes': [128, 256, 512, 768, 1024]})
    return actors


def attack_actors(protocols, seed, difficulty, duration):
    rng = random.Random(seed)
    actors = []
    for protocol in protocols:
        group_start = len(actors)
        budget_rng = random.Random(seed - difficulty * 1000000 + {'http': 101, 'syn': 202, 'udp': 303}[protocol])
        target_mean = budget_rng.uniform(*{'http': (90, 180), 'syn': (120, 240), 'udp': (100 * 1024, 180 * 1024)}[protocol])
        n = {1: 2, 2: 4, 3: 12}[difficulty]
        ips = rng.sample(POOLS['attack_' + protocol], n)
        rates = [[] for _ in ips]
        total = rng.uniform(*{'http': (90, 180), 'syn': (120, 240), 'udp': (120, 240)}[protocol])
        active = list(range(n))
        remaining = 0
        on = False
        for j in range(int(duration * 4)):
            if remaining <= 0:
                on = not on
                mean_duration = (1.5 if on else .8) if difficulty < 3 else rng.uniform(.3, 1.5)
                remaining = max(.25, rng.expovariate(1 / mean_duration))
            remaining -= .25
            if difficulty == 3 and j % 12 == 0:
                active = rng.sample(range(n), 6)
            if j % 4 == 0 or j == 0:
                weights = [rng.gammavariate(2, 1) if difficulty > 1 else 1 for _ in active]
                allocation = {k: v / sum(weights) for k, v in zip(active, weights)}
            pressure = total * (1.6 if on else .15)
            for k in range(n):
                rates[k].append(min(180, pressure * allocation.get(k, 0)))
        for i, ip in enumerate(ips):
            actors.append({'role': 'attack', 'protocol': protocol, 'ip': ip,
                           'rates': rates[i], 'seed': rng.randrange(2**31),
                           'reuse': {1: [40, 100], 2: [3, 45], 3: [1, 25]}[difficulty],
                           'sizes': [768] if difficulty == 1 else [256, 512, 768, 1024]
                           if difficulty == 2 else [128, 256, 512, 768, 1024],
                           'complete_fraction': rng.uniform(*{1: (0, .03), 2: (.05, .25), 3: (.3, .7)}[difficulty]),
                           'repeat_fraction': rng.uniform(.01, .12)})
        group = actors[group_start:]
        # Equalize the offered episode-average budget across difficulty, while retaining pulse shape.
        # HTTP/SYN use events/s. UDP uses expected victim IP bytes/s, not query bytes/s.
        weights = [sum(20 + 8 + len(dns_response(dns_query(1, size))) for size in a['sizes']) / len(a['sizes'])
                   if protocol == 'udp' else 1 for a in group]
        def mean_at(scale):
            return sum(sum(min(200, r * scale) for r in actor['rates']) * weight
                       for actor, weight in zip(group, weights)) / (duration * 4)
        lo, hi = 0, 1
        while mean_at(hi) < target_mean:
            hi *= 2
            if hi > 1e6:
                raise RuntimeError('Cannot match bounded traffic budget')
        for _ in range(40):
            mid = (lo + hi) / 2
            if mean_at(mid) < target_mean:
                lo = mid
            else:
                hi = mid
        for actor in group:
            actor['rates'] = [min(200, r * hi) for r in actor['rates']]
            actor['episode_target_mean'] = target_mean
            actor['budget_unit'] = 'victim_IP_bytes_per_second' if protocol == 'udp' else 'events_per_second'
    return actors


def plans(duration=16, repetitions=5, master=20261119):
    output = []
    profiles = {'http': ['http'], 'syn': ['syn'], 'udp': ['udp'], 'mixed': ['http', 'syn', 'udp']}
    for repetition in range(repetitions):
        split = 'train' if repetition < repetitions - 2 else 'validation' if repetition == repetitions - 2 else 'test'
        for profile_index, (profile, protocols) in enumerate(profiles.items()):
            base_seed = master + 10000 * profile_index + repetition * 100
            for difficulty in (1, 2, 3):
                attack_seed = base_seed + difficulty * 1000000
                plan = {'episode': f'{profile}-d{difficulty}-r{repetition:02d}',
                        'split': split, 'profile': profile, 'protocols': protocols,
                        'difficulty': difficulty, 'duration': duration,
                        'normal_seed': base_seed, 'attack_seed': attack_seed,
                        'actors': normal_actors(protocols, base_seed, duration)
                        + attack_actors(protocols, attack_seed, difficulty, duration)}
                check_plan(plan)
                output.append(plan)
    # Split assignment is fixed before execution; randomize collection order to avoid time/order confounding.
    random.Random(master + 7).shuffle(output)
    return output


def launch(role, args, log):
    stream = Path(log).open('ab')
    proc = subprocess.Popen(['ip', 'netns', 'exec', PREFIX + role, *map(str, args)],
                            stdout=stream, stderr=stream, start_new_session=True)
    stream.close()
    return proc


def stop(proc, sig=signal.SIGTERM):
    if proc.poll() is None:
        os.killpg(proc.pid, sig)
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()


def run_episode(plan, root):
    folder = root / 'episodes' / plan['episode']
    if (folder / 'complete.json').exists():
        return
    if folder.exists():
        raise RuntimeError(f'Incomplete episode exists: {folder}; inspect it before retrying')
    folder.mkdir(parents=True)
    children = []
    monitored = {}
    stop_monitor = threading.Event()
    monitor_thread = None
    started = time.monotonic()
    try:
        http = launch('server', [PYTHON, BASE / 'mlp_services.py', 'http', '--log', folder / 'http-ingress.jsonl'], folder / 'http-service.log')
        children.append(http)
        monitored['victim_http'] = psutil.Process(http.pid)
        capture = launch('server', ['tcpdump', '-i', 'eth0', '-U', '-B', '4096', '-s', '0', '-w', folder / 'traffic.pcap',
                                    'host', SERVER, 'and', '(', 'tcp', 'port', '8081', 'or', 'udp', 'port', '9998', ')'], folder / 'tcpdump.log')
        children.append(capture)
        for _ in range(50):
            if 'listening on' in (folder / 'tcpdump.log').read_text():
                break
            if capture.poll() is not None or http.poll() is not None:
                raise RuntimeError(f'Service startup failed in {folder}')
            time.sleep(.05)
        else:
            raise RuntimeError('Capture startup timed out')
        plan['start'] = time.time() + 1.0
        (folder / 'plan.json').write_text(json.dumps(plan, indent=2))
        workers = []
        for role, program, mode, file in [('normal', 'normal_client.py', ['users'], 'normal-access.jsonl'),
                                           ('server', 'normal_client.py', ['dns-user'], 'normal-dns.jsonl'),
                                           ('attack', 'attack_generator.py', [], 'attack-sent.jsonl')]:
            proc = launch(role, [PYTHON, BASE / program, *mode, '--plan', folder / 'plan.json',
                                '--output', folder / file], folder / (program + '-' + role + '.log'))
            children.append(proc)
            workers.append(proc)
            monitored[role + ('_dns' if mode == ['dns-user'] else '')] = psutil.Process(proc.pid)
        def monitor():
            for process in monitored.values():
                try:
                    process.cpu_percent()
                except psutil.Error:
                    pass
            with (folder / 'resources.jsonl').open('w', buffering=1) as out:
                while not stop_monitor.wait(.5):
                    sample = {'time': time.time(), 'components': {}}
                    for role, process in monitored.items():
                        try:
                            sample['components'][role] = {'cpu_percent_one_core': process.cpu_percent(),
                                                          'rss_bytes': process.memory_info().rss}
                        except psutil.Error:
                            pass
                    out.write(json.dumps(sample) + '\n')
        monitor_thread = threading.Thread(target=monitor, daemon=True)
        monitor_thread.start()
        deadline = plan['start'] + plan['duration'] + 8
        for worker in workers:
            worker.wait(timeout=max(1, deadline - time.time()))
            if worker.returncode:
                raise RuntimeError(f'Generator failed in {folder}')
        time.sleep(.3)
        stop(capture, signal.SIGINT)
        stop(http)
        stats = (folder / 'tcpdump.log').read_text()
        if '0 packets dropped by kernel' not in stats:
            raise RuntimeError(f'Capture quality check failed: {stats}')
        (folder / 'complete.json').write_text(json.dumps({'wall_seconds': round(time.monotonic() - started, 3),
                                                        'capture_drops': 0}))
    finally:
        stop_monitor.set()
        if monitor_thread:
            monitor_thread.join(timeout=2)
        for child in reversed(children):
            stop(child)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', required=True)
    p.add_argument('--duration', type=int, default=16, choices=range(8, 31))
    p.add_argument('--repetitions', type=int, default=5, choices=range(3, 11))
    p.add_argument('--max-episodes', type=int)
    p.add_argument('--preview', action='store_true', help='Paired three-difficulty mixed-traffic preview only')
    p.add_argument('--seed', type=int, default=20261119)
    a = p.parse_args()
    if os.geteuid() != 0:
        p.error('Run inside the Ubuntu VM with sudo')
    root = Path(a.output).resolve()
    root.mkdir(parents=True, exist_ok=True)
    schedule = plans(a.duration, a.repetitions, a.seed)
    if a.preview:
        schedule = sorted([p for p in schedule if p['profile'] == 'mixed' and p['episode'].endswith('r00')],
                          key=lambda p: p['difficulty'])
    if a.max_episodes:
        schedule = schedule[:a.max_episodes]
    manifest = {'version': 2, 'generator_seed': a.seed, 'duration': a.duration,
                'episodes': schedule, 'features_from': 'HTTP ingress log + real server-interface PCAP',
                'normal_traffic': 'independent client; paired normal seeds within each split across difficulty',
                'defense': 'No adaptive limiting during classification data collection',
                'matched_budgets': 'Expected mean HTTP requests/s, SYN events/s, and victim UDP IP bytes/s match across difficulty within paired episodes',
                'network': 'Dedicated d9m-* namespaces, private /24, no default routes; original d9-* untouched'}
    manifest['source_sha256'] = {name: hashlib.sha256((BASE / name).read_bytes()).hexdigest()
                                 for name in ('build_mlp_dataset.py', 'mlp_common.py', 'mlp_services.py',
                                              'attack_generator.py', 'normal_client.py')}
    manifest_path = root / 'manifest.json'
    if manifest_path.exists():
        if json.loads(manifest_path.read_text()) != manifest:
            raise RuntimeError('Existing manifest differs; use a new output directory')
    else:
        manifest_path.write_text(json.dumps(manifest, indent=2))
    services = []
    if set(NAMES).intersection(s.split()[0] for s in command(['ip', 'netns', 'list']).stdout.splitlines()):
        raise RuntimeError('A d9m experiment is already running; leaving it untouched')
    try:
        net_up()
        services.append(launch('normal', [PYTHON, BASE / 'normal_client.py', 'dns-peers'], root / 'normal-dns-peers.log'))
        services.append(launch('reflector', [PYTHON, BASE / 'mlp_services.py', 'reflector'], root / 'reflector.log'))
        time.sleep(.3)
        if any(s.poll() is not None for s in services):
            raise RuntimeError('DNS service startup failed')
        for i, plan in enumerate(schedule):
            if any(hashlib.sha256((BASE / name).read_bytes()).hexdigest() != digest
                   for name, digest in manifest['source_sha256'].items()):
                raise RuntimeError('Generator source changed during collection; start a new dataset version')
            run_episode(plan, root)
            print(json.dumps({'completed': i + 1, 'total': len(schedule), 'episode': plan['episode'],
                              'split': plan['split']}, ensure_ascii=False), flush=True)
    finally:
        for service in services:
            stop(service)
        net_down()


if __name__ == '__main__':
    main()
