"""Build a train/validation replay cache with newly frozen MLPs and OLD capacity/limits."""
import argparse
import gzip
import json
from pathlib import Path
from qlearning.q_replay_data import build_cache, digest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset', type=Path)
    p.add_argument('--models', type=Path, required=True)
    p.add_argument('--original', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    original = json.loads((a.original / 'run-spec.json').read_text())
    provisional = a.output / 'provisional-cache.json.gz'
    data = build_cache(a.dataset, a.models, provisional)
    assert all(e['split'] in ('train', 'validation') and e['duration'] == 32 for e in data['episodes'])
    unused = data['calibration']
    data['calibration'] = original['calibration']
    data['version'] = 'q-duration32-trainval-20261126'
    data['calibration_note'] = 'Copied original 16-second capacity and per-IP limits; new calibration is NOT used'
    target = a.output / 'replay-inputs.json.gz'
    with gzip.open(target, 'wt') as f:
        json.dump(data, f, separators=(',', ':'))
    provisional.unlink()
    spec = {'cache_sha256': digest(target), 'calibration': data['calibration'], 'source_hashes': data['source_hashes'],
            'unused_new_train_calibration': unused, 'capacity_and_limits_frozen': True,
            'original_run_spec_sha256': digest(a.original / 'run-spec.json'),
            'test_included': False, 'code_sha256': digest(__file__)}
    (a.output / 'run-spec.json').write_text(json.dumps(spec, indent=2))
    print(json.dumps({'episodes': len(data['episodes']), 'cache_sha256': digest(target)}), flush=True)


if __name__ == '__main__':
    main()
