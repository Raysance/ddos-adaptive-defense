"""Train only three full-data MLPs on 32s train/validation; no test is loaded."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import time
import joblib
import numpy as np
from mlp.train_mlp import fit_one, metrics, matrix
from mlp_common import FEATURES


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset', type=Path)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--seed', type=int, default=2718)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    manifest = json.loads((a.dataset / 'manifest.json').read_text())
    rows = list(csv.DictReader((a.dataset / 'features.csv').open()))
    assert all(r['split'] in ('train', 'validation') for r in rows)
    assert all(e['duration'] == 32 for e in manifest['episodes'])
    for key in ('episode', 'normal_seed', 'attack_seed'):
        assert not {e[key] for e in manifest['episodes'] if e['split'] == 'train'} & {
            e[key] for e in manifest['episodes'] if e['split'] == 'validation'}
    configs, started = [], time.monotonic()
    for protocol, features in FEATURES.items():
        train = [r for r in rows if r['protocol'] == protocol and r['split'] == 'train']
        validation = [r for r in rows if r['protocol'] == protocol and r['split'] == 'validation']
        model, history, epoch = fit_one(train, validation, features, a.seed)
        folder = a.output / f'{protocol}-train-mixed_full'
        folder.mkdir()
        joblib.dump(model, folder / 'model.joblib', compress=3)
        net, prep = model.named_steps['mlp'], model.named_steps['preprocessing']
        np.savez_compressed(folder / 'weights.npz', **{f'W{i}': w for i, w in enumerate(net.coefs_)},
                            **{f'b{i}': b for i, b in enumerate(net.intercepts_)},
                            impute=prep.named_steps['impute'].statistics_, mean=prep.named_steps['scale'].mean_,
                            scale=prep.named_steps['scale'].scale_)
        val_metrics = metrics(np.array([int(r['label']) for r in validation]), model.predict_proba(matrix(validation, features))[:, 1])
        config = {'protocol': protocol, 'features': features, 'architecture': [3, 32, 16, 1],
                  'training_regime': 'mixed_full', 'seed': a.seed, 'threshold': .5,
                  'selected_epoch': epoch, 'training_samples': len(train), 'validation_samples': len(validation),
                  'dataset_sha256': sha(a.dataset / 'features.csv'), 'model_sha256': sha(folder / 'model.joblib'),
                  'validation': val_metrics, 'test_loaded': False,
                  'training_implementation_sha256': sha(Path(__file__).with_name('train_mlp.py'))}
        (folder / 'config.json').write_text(json.dumps(config, indent=2))
        (folder / 'training-history.json').write_text(json.dumps(history, indent=2))
        (folder / 'training-row-ids.json').write_text(json.dumps([{k: r[k] for k in ('episode', 'ip', 'window_end')} for r in train]))
        configs.append(config)
        print(protocol, epoch, val_metrics, flush=True)
    (a.output / 'run.json').write_text(json.dumps({'models': configs, 'wall_seconds': time.monotonic() - started,
                                                 'test_loaded': False, 'code_sha256': sha(__file__)}, indent=2))


if __name__ == '__main__':
    main()
