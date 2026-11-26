"""32-second evaluation capture using frozen v4 source in an isolated runtime.

Only the original 30-second plan validator is extended to 32 seconds in the
copied runtime. Rate/size/identity distributions and all original files stay
unchanged. No policy training or tuning is performed.
"""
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


def extend_duration_guard(source):
    old = "if not 5 <= plan['duration'] <= 30:"
    message = "An episode must last 5–30 seconds"
    assert source.count(old) == 1 and source.count(message) == 1
    return source.replace(old, "if not 5 <= plan['duration'] <= 32:").replace(message, 'An episode must last 5–32 seconds')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--runtime', type=Path, required=True)
    p.add_argument('--original-dataset', type=Path, required=True)
    p.add_argument('--previous-holdout', type=Path, required=True)
    p.add_argument('--selection', type=Path, required=True)
    p.add_argument('--seed', type=int, default=2026112601)
    p.add_argument('--worker', action='store_true')
    a = p.parse_args()
    if os.geteuid() != 0:
        p.error('Run inside the dedicated Ubuntu VM with sudo')
    for key in ('output', 'runtime', 'original_dataset', 'previous_holdout', 'selection'):
        setattr(a, key, getattr(a, key).resolve())
    source_manifest = json.loads((a.original_dataset / 'manifest.json').read_text())
    if not a.worker:
        # Preserve every original source hash; only the copied guard changes.
        base = Path(__file__).resolve().parent
        for name, expected in source_manifest['source_sha256'].items():
            assert sha(base / name) == expected, name
        a.output.mkdir(parents=True, exist_ok=False)
        a.runtime.mkdir(parents=True, exist_ok=False)
        snapshot = a.output / 'source-snapshot'
        snapshot.mkdir()
        for name in source_manifest['source_sha256']:
            text = (base / name).read_text()
            if name == 'mlp_common.py':
                text = extend_duration_guard(text)
            (a.runtime / name).write_text(text)
            (snapshot / name).write_text(text)
        shutil.copy2(__file__, a.runtime / Path(__file__).name)
        shutil.copy2(__file__, snapshot / Path(__file__).name)
        (a.runtime / '.venv').symlink_to(base / '.venv', target_is_directory=True)
        args = [str(a.runtime / '.venv/bin/python'), str(a.runtime / Path(__file__).name), '--worker']
        for key in ('output', 'runtime', 'original_dataset', 'previous_holdout', 'selection', 'seed'):
            args.extend(['--' + key.replace('_', '-'), str(getattr(a, key))])
        subprocess.run(args, check=True)
        return

    from build_mlp_dataset import plans, run_episode, net_up, net_down, launch, stop, command, NAMES, BASE, PYTHON
    assert BASE == a.runtime
    selection = json.loads(a.selection.read_text())
    for protocol, item in selection['protocols'].items():
        for name in ('qtable', 'policy'):
            assert sha(a.selection.parent / protocol / (name + '.npy')) == item[name + '_sha256']
    schedule = [e for e in plans(duration=32, repetitions=10, master=a.seed) if e['split'] == 'test']
    assert len(schedule) == 24
    prior = source_manifest['episodes'] + json.loads((a.previous_holdout / 'manifest.json').read_text())['episodes']
    for key in ('normal_seed', 'attack_seed'):
        assert not {e[key] for e in prior} & {e[key] for e in schedule}
    hashes = {name: sha(BASE / name) for name in source_manifest['source_sha256']}
    manifest = {k: v for k, v in source_manifest.items() if k != 'episodes'}
    manifest.update(episodes=schedule, duration=32, generator_seed=a.seed, preview_only=False,
                    purpose='32-second frozen-policy evaluation only; no training or checkpoint selection',
                    source_sha256=hashes, original_source_sha256=source_manifest['source_sha256'],
                    runtime_delta='Only mlp_common.py check_plan upper bound/message 30 -> 32; copied runtime only',
                    frozen_selection_sha256=sha(a.selection),
                    evaluation_intervals={'warmup': [0, 5], 'controlled': [5, 32], 'early': [5, 16], 'late': [16, 32]},
                    temporal_comparison='New 32-second draws; not an identical prefix of old 16-second episodes. '
                                        'Length affects RNG consumption and full-episode budget normalization.')
    (a.output / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    (a.output / 'frozen-selection.json').write_text(a.selection.read_text())
    if set(NAMES).intersection(s.split()[0] for s in command(['ip', 'netns', 'list']).stdout.splitlines()):
        raise RuntimeError('Existing d9m network; leave it untouched')
    children = []
    try:
        net_up()
        children.append(launch('normal', [PYTHON, BASE / 'normal_client.py', 'dns-peers'], a.output / 'normal-dns-peers.log'))
        children.append(launch('reflector', [PYTHON, BASE / 'mlp_services.py', 'reflector'], a.output / 'reflector.log'))
        time.sleep(.3)
        for i, plan in enumerate(schedule):
            assert all(sha(BASE / name) == expected for name, expected in hashes.items())
            if any(child.poll() is not None for child in children):
                raise RuntimeError('DNS service failure')
            run_episode(plan, a.output)
            print(json.dumps({'completed': i + 1, 'total': len(schedule), 'episode': plan['episode']}), flush=True)
    finally:
        for child in children:
            stop(child)
        net_down()


if __name__ == '__main__':
    main()
