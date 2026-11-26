"""Frozen-model 180-second test-only collection in two isolated CPU-pinned lanes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def long_runtime_source(text, lane):
    replacements = {
        "if not 5 <= plan['duration'] <= 30:": "if not 5 <= plan['duration'] <= 180:",
        'An episode must last 5–30 seconds': 'An episode must last 5–180 seconds',
        "PREFIX = 'd9m-'": f"PREFIX = 'd9l{lane}-'",
        'if len(output) > 10000:': 'if len(output) > 10000 * max(1, math.ceil(duration / 30)):',
    }
    for old, new in replacements.items():
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--runtime', type=Path, required=True)
    p.add_argument('--original-dataset', type=Path, required=True)
    p.add_argument('--exclude', type=Path, action='append', default=[])
    p.add_argument('--selection', type=Path, required=True)
    p.add_argument('--seed', type=int, default=2026112604)
    a = p.parse_args()
    if os.geteuid() != 0 or len(os.sched_getaffinity(0)) < 4:
        p.error('Run as root in the dedicated four-vCPU Ubuntu VM')
    a.output, a.runtime = a.output.resolve(), a.runtime.resolve()
    base = Path(__file__).resolve().parent
    original = json.loads((a.original_dataset / 'manifest.json').read_text())
    selection = json.loads(a.selection.read_text())
    for name, expected in original['source_sha256'].items():
        assert sha(base / name) == expected, name
    for protocol, item in selection['protocols'].items():
        for name in ('qtable', 'policy'):
            assert sha(a.selection.parent / protocol / (name + '.npy')) == item[name + '_sha256']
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
            if name == 'mlp_common.py': text = long_runtime_source(text, lane)
            (stage / name).write_text(text); (snapshot / name).write_text(text)
        for name in ('collect_q_parallel.py', 'collect_q_duration.py', 'collect_q_long.py'):
            shutil.copy2(base / name, stage / name); shutil.copy2(base / name, snapshot / name)
        (stage / '.venv').symlink_to(base / '.venv', target_is_directory=True)
        hashes[str(lane)] = {name: sha(stage / name) for name in original['source_sha256']}
    sys.path.insert(0, str(a.runtime / 'lane0'))
    from build_mlp_dataset import plans
    from mlp_common import events
    schedule = plans(duration=180, repetitions=3, master=a.seed)
    # All three new, unused repetition groups are reserved exclusively for test.
    for episode in schedule: episode['split'] = 'test'
    assert len(schedule) == 36
    excluded = list(original['episodes'])
    for root in a.exclude:
        excluded.extend(json.loads((root / 'manifest.json').read_text())['episodes'])
    for key in ('normal_seed', 'attack_seed'):
        assert not {e[key] for e in excluded} & {e[key] for e in schedule}
    # Preflight all deterministic schedules; the rate limit is still <=200/s.
    counts = [{'episode': e['episode'], 'maximum_source_events': max(len(events(actor, 180)) for actor in e['actors'])}
              for e in schedule]
    manifest = {k: v for k, v in original.items() if k != 'episodes'}
    manifest.update(episodes=schedule, duration=180, generator_seed=a.seed, preview_only=False,
                    purpose='180-second sustained-control test only; models frozen, no retraining or tuning',
                    source_sha256=hashes['0'], lane_source_sha256=hashes,
                    original_source_sha256=original['source_sha256'],
                    runtime_delta='Copied runtime: duration bound 30->180, namespace prefix per lane, '
                                  'per-source total event bound scales by ceil(duration/30); rate/size/IP distributions unchanged',
                    concurrency=2, cpus_per_lane=2, vm_vcpus=4,
                    frozen_selection_sha256=sha(a.selection), calibration=selection['calibration'],
                    temporal_comparison='New draws, not an identical extension of old episodes; full-duration normalization unchanged',
                    planned_analysis={'control': [5, 180], 'bins_seconds': 10,
                                      'minutes': [[5, 60], [60, 120], [120, 180]],
                                      'prespecified_example': 'mixed-switching-d3-r00',
                                      'transition_alignment': 'planned attack-mode boundary, preceding dwell >=5s and following dwell >=10s; descriptive only'})
    (a.output / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    (a.output / 'frozen-selection.json').write_text(a.selection.read_text())
    (a.output / 'event-preflight.json').write_text(json.dumps(counts, indent=2))
    for i, plan in enumerate(schedule):
        (a.output / 'queue/pending' / f'{i:03d}-{plan["episode"]}.json').write_text(json.dumps(plan))
    children, streams = [], []
    try:
        for lane in range(2):
            stage = a.runtime / f'lane{lane}'
            stream = (a.output / f'lane{lane}.log').open('w'); streams.append(stream)
            children.append(subprocess.Popen([str(stage / '.venv/bin/python'), str(stage / 'collect_q_parallel.py'),
                            '--output', str(a.output), '--runtime', str(stage), '--worker', str(lane)], stdout=stream, stderr=subprocess.STDOUT))
        while any(child.poll() is None for child in children):
            if any(child.poll() not in (None, 0) for child in children):
                raise RuntimeError('Capture lane failed; all partial evidence preserved')
            time.sleep(1)
        assert all(child.returncode == 0 for child in children)
        assert len(list((a.output / 'queue/done').glob('*.json'))) == 36
    finally:
        for child in children:
            if child.poll() is None: child.terminate(); child.wait()
        for stream in streams: stream.close()


if __name__ == '__main__':
    main()
