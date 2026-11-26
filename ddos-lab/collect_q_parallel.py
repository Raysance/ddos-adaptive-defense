"""Two isolated 32-second capture lanes sharing only a predeclared job queue.

Lane 0 starts beside the ongoing test collection. Lane 1 starts only after
that collection releases its network. Thus at most two captures run at once.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
from collect_q_duration import extend_duration_guard


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def worker(a):
    available = sorted(os.sched_getaffinity(0))
    if len(available) < 4:
        raise RuntimeError('Formal two-lane capture requires four vCPUs')
    affinity = available[2 * a.worker:2 * a.worker + 2]
    os.sched_setaffinity(0, affinity)
    def terminate(signum, frame):
        raise KeyboardInterrupt('Capture lane terminated; clean up owned namespaces')
    signal.signal(signal.SIGTERM, terminate)
    from build_mlp_dataset import net_up, net_down, launch, stop, run_episode, NAMES, BASE, PYTHON, command
    manifest = json.loads((a.output / 'manifest.json').read_text())
    hashes = manifest['lane_source_sha256'][str(a.worker)]
    assert BASE == a.runtime
    if set(NAMES).intersection(s.split()[0] for s in command(['ip', 'netns', 'list']).stdout.splitlines()):
        raise RuntimeError('Capture namespace already exists')
    children = []
    try:
        net_up()
        children.append(launch('normal', [PYTHON, BASE / 'normal_client.py', 'dns-peers'], a.output / f'lane{a.worker}-dns.log'))
        children.append(launch('reflector', [PYTHON, BASE / 'mlp_services.py', 'reflector'], a.output / f'lane{a.worker}-reflector.log'))
        time.sleep(.3)
        while True:
            claimed = None
            for job in sorted((a.output / 'queue/pending').glob('*.json')):
                dest = a.output / 'queue/claimed' / job.name
                try:
                    job.rename(dest)
                    claimed = dest
                    break
                except FileNotFoundError:
                    continue
            if claimed is None:
                break
            if any(child.poll() is not None for child in children):
                raise RuntimeError('DNS service failure')
            assert all(sha(BASE / name) == expected for name, expected in hashes.items())
            plan = json.loads(claimed.read_text())
            run_episode(plan, a.output)
            (a.output / 'episodes' / plan['episode'] / 'capture-lane.json').write_text(json.dumps({'lane': a.worker, 'cpu_affinity': affinity}))
            claimed.rename(a.output / 'queue/done' / claimed.name)
            print(json.dumps({'episode': plan['episode'], 'lane': a.worker,
                              'completed': len(list((a.output / 'queue/done').glob('*.json'))),
                              'total': len(manifest['episodes'])}), flush=True)
    finally:
        for child in children:
            stop(child)
        net_down()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--runtime', type=Path, required=True)
    p.add_argument('--original-dataset', type=Path)
    p.add_argument('--exclude', type=Path, action='append', default=[])
    p.add_argument('--wait-for-network', type=Path)
    p.add_argument('--seed', type=int, default=2026112602)
    p.add_argument('--worker', type=int, choices=(0, 1))
    a = p.parse_args()
    if os.geteuid() != 0:
        p.error('Run in the isolated Ubuntu VM with sudo')
    a.output, a.runtime = a.output.resolve(), a.runtime.resolve()
    if a.worker is not None:
        worker(a)
        return
    if len(os.sched_getaffinity(0)) < 4:
        raise RuntimeError('Formal two-lane capture requires four vCPUs; preserve the two-vCPU pilot separately')
    base = Path(__file__).resolve().parent
    original = json.loads((a.original_dataset / 'manifest.json').read_text())
    for name, expected in original['source_sha256'].items():
        assert sha(base / name) == expected, name
    a.output.mkdir(parents=True, exist_ok=False)
    a.runtime.mkdir(parents=True, exist_ok=False)
    for name in ('pending', 'claimed', 'done'):
        (a.output / 'queue' / name).mkdir(parents=True)
    hashes = {}
    for lane in range(2):
        stage = a.runtime / f'lane{lane}'
        snapshot = a.output / 'source-snapshot' / f'lane{lane}'
        stage.mkdir(); snapshot.mkdir(parents=True)
        for name in original['source_sha256']:
            text = (base / name).read_text()
            if name == 'mlp_common.py':
                text = extend_duration_guard(text)
                assert text.count("PREFIX = 'd9m-'") == 1
                text = text.replace("PREFIX = 'd9m-'", f"PREFIX = 'd9p{lane}-'")
            (stage / name).write_text(text); (snapshot / name).write_text(text)
        for name in ('collect_q_parallel.py', 'collect_q_duration.py'):
            shutil.copy2(base / name, stage / name); shutil.copy2(base / name, snapshot / name)
        (stage / '.venv').symlink_to(base / '.venv', target_is_directory=True)
        hashes[str(lane)] = {name: sha(stage / name) for name in original['source_sha256']}
    # Staged modules change only the duration guard and namespace prefix.
    sys.path.insert(0, str(a.runtime / 'lane0'))
    from build_mlp_dataset import plans
    schedule = [e for e in plans(duration=32, repetitions=5, master=a.seed) if e['split'] in ('train', 'validation')]
    assert len(schedule) == 48 and sum(e['split'] == 'train' for e in schedule) == 36
    excluded = original['episodes']
    for root in a.exclude:
        excluded += json.loads((root / 'manifest.json').read_text())['episodes']
    for key in ('normal_seed', 'attack_seed'):
        assert not {e[key] for e in excluded} & {e[key] for e in schedule}
    manifest = {k: v for k, v in original.items() if k != 'episodes'}
    manifest.update(episodes=schedule, duration=32, generator_seed=a.seed, preview_only=False,
                    purpose='32-second training/validation; independent test collected separately',
                    source_sha256=hashes['0'], lane_source_sha256=hashes,
                    original_source_sha256=original['source_sha256'],
                    runtime_delta='Copied runtime only: duration guard 30 -> 32 and isolated namespace prefix per lane',
                    concurrency=2, cpus_per_lane=2, vm_vcpus=4, test_used_for_selection=False)
    (a.output / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    for i, plan in enumerate(schedule):
        (a.output / 'queue/pending' / f'{i:03d}-{plan["episode"]}.json').write_text(json.dumps(plan))
    children, streams = [], []
    def start(lane):
        stage = a.runtime / f'lane{lane}'
        stream = (a.output / f'lane{lane}.log').open('w')
        streams.append(stream)
        children.append(subprocess.Popen([str(stage / '.venv/bin/python'), str(stage / 'collect_q_parallel.py'),
                         '--output', str(a.output), '--runtime', str(stage), '--worker', str(lane)], stdout=stream, stderr=subprocess.STDOUT))
    try:
        start(0)
        while a.wait_for_network and a.wait_for_network.exists():
            if children[0].poll() not in (None, 0):
                raise RuntimeError('First capture lane failed; inspect preserved output')
            time.sleep(1)
        start(1)
        while any(child.poll() is None for child in children):
            if any(child.poll() not in (None, 0) for child in children):
                raise RuntimeError('Capture lane failed; inspect preserved output')
            time.sleep(1)
        assert all(child.returncode == 0 for child in children)
        assert len(list((a.output / 'queue/done').glob('*.json'))) == 48
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate(); child.wait()
        for stream in streams:
            stream.close()


if __name__ == '__main__':
    main()
