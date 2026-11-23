"""Additional test-only capture with the frozen v4 generator. No training occurs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time
from build_mlp_dataset import (plans, run_episode, net_up, net_down, launch, stop,
                              command, NAMES, BASE, PYTHON)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--seed', type=int, default=2026112307)
    p.add_argument('--original-dataset', type=Path, required=True)
    p.add_argument('--selection', type=Path, required=True, help='Frozen selected policy manifest before capture')
    a = p.parse_args()
    if os.geteuid() != 0:
        p.error('Run in the isolated Ubuntu VM with sudo')
    if not a.selection.exists():
        p.error('Freeze policy selection before collecting independent test data')
    a.output.mkdir(parents=True, exist_ok=False)
    old = json.loads((a.original_dataset / 'manifest.json').read_text())
    schedule = [e for e in plans(duration=16, repetitions=10, master=a.seed) if e['split'] == 'test']
    assert len(schedule) == 24
    assert not {e['normal_seed'] for e in old['episodes']} & {e['normal_seed'] for e in schedule}
    assert not {e['attack_seed'] for e in old['episodes']} & {e['attack_seed'] for e in schedule}
    for name, expected in old['source_sha256'].items():
        assert hashlib.sha256((BASE / name).read_bytes()).hexdigest() == expected, name
    manifest = {k: v for k, v in old.items() if k != 'episodes'}
    manifest.update(episodes=schedule, generator_seed=a.seed, preview_only=False,
                    purpose='new-seed held-out evaluation only; no fitting or tuning',
                    frozen_selection_sha256=hashlib.sha256(a.selection.read_bytes()).hexdigest())
    (a.output / 'manifest.json').write_text(json.dumps(manifest, indent=2))
    (a.output / 'frozen-selection.json').write_text(a.selection.read_text())
    if set(NAMES).intersection(s.split()[0] for s in command(['ip', 'netns', 'list']).stdout.splitlines()):
        raise RuntimeError('Existing d9m experiment; leave it untouched')
    children = []
    try:
        net_up()
        children.append(launch('normal', [PYTHON, BASE / 'normal_client.py', 'dns-peers'], a.output / 'normal-dns-peers.log'))
        children.append(launch('reflector', [PYTHON, BASE / 'mlp_services.py', 'reflector'], a.output / 'reflector.log'))
        time.sleep(.3)
        for i, plan in enumerate(schedule):
            if any(child.poll() is not None for child in children):
                raise RuntimeError('DNS service failure')
            for name, expected in old['source_sha256'].items():
                assert hashlib.sha256((BASE / name).read_bytes()).hexdigest() == expected
            run_episode(plan, a.output)
            print(json.dumps({'completed': i + 1, 'total': len(schedule), 'episode': plan['episode']}), flush=True)
    finally:
        for child in children:
            stop(child)
        net_down()


if __name__ == '__main__':
    main()
