"""Frozen-feature TabM trial. Select epochs using validation only; no test predictions here."""
import argparse
import copy
import csv
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import random
import time

import joblib
import numpy as np
import torch
from sklearn.impute import SimpleImputer
from sklearn.metrics import log_loss
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from sklearn.utils.class_weight import compute_sample_weight
from tabm import TabM

from mlp_common import FEATURES
from tabm_trial.tabm_model import ARCHITECTURE, TabMRisk, matrix, predict_tensor
from mlp.train_mlp import metrics


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def train_one(train, validation, protocol, seed, folder, architecture):
    started = time.monotonic()
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    features = FEATURES[protocol]
    y = np.array([int(r['label']) for r in train])
    yv = np.array([int(r['label']) for r in validation])
    preprocessing = Pipeline([
        ('impute', SimpleImputer(strategy='median', keep_empty_features=True)),
        ('log1p', FunctionTransformer(np.log1p)), ('scale', StandardScaler())])
    x = torch.tensor(preprocessing.fit_transform(matrix(train, features)), dtype=torch.float32)
    xv = torch.tensor(preprocessing.transform(matrix(validation, features)), dtype=torch.float32)
    targets = torch.tensor(y, dtype=torch.float32)
    weights = torch.tensor(compute_sample_weight('balanced', y), dtype=torch.float32)
    model = TabM.make(**architecture)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.0003)
    best_key, stale, history = (-1, -float('inf')), 0, []
    for epoch in range(1, 301):
        model.train()
        for indices in torch.randperm(len(x)).split(256):
            optimizer.zero_grad(set_to_none=True)
            logits = model(x[indices]).squeeze(-1)
            # Each member is supervised separately, as in the official TabM recipe.
            loss = torch.nn.functional.binary_cross_entropy_with_logits(
                logits, targets[indices, None].expand_as(logits), reduction='none')
            loss = (loss.mean(dim=1) * weights[indices]).mean()
            loss.backward()
            optimizer.step()
        probability = predict_tensor(model, xv)
        values = metrics(yv, probability)
        val_loss = float(log_loss(yv, probability, labels=[0, 1]))
        key = (values['balanced_accuracy'], -val_loss)
        history.append(dict(epoch=epoch, validation_balanced_accuracy=key[0], validation_log_loss=val_loss))
        if key > best_key:
            best_key, best_epoch, stale = key, epoch, 0
            best_weights = copy.deepcopy(model.state_dict())
        else:
            stale += 1
        if epoch >= 50 and stale >= 35:
            break
    model.load_state_dict(best_weights)
    probability = predict_tensor(model, xv)
    folder.mkdir(parents=True, exist_ok=False)
    torch.save(best_weights, folder / 'weights.pt')
    joblib.dump(preprocessing, folder / 'preprocessing.joblib', compress=3)
    config = dict(protocol=protocol, features=features, architecture=architecture,
                  seed=seed, selected_epoch=best_epoch, epochs_run=len(history),
                  training_rows=len(train), validation_rows=len(validation),
                  threshold=0.5, parameters=sum(p.numel() for p in model.parameters()),
                  preprocessing='train-only median -> log1p -> StandardScaler',
                  sample_weight='balanced', inference='mean of member sigmoid probabilities',
                  seconds=round(time.monotonic() - started, 3),
                  validation=metrics(yv, probability))
    write_json(folder / 'config.json', config)
    write_json(folder / 'training-history.json', history)
    write_json(folder / 'training-row-ids.json', [
        {k: r[k] for k in ('episode', 'ip', 'window_end')} for r in train])
    np.testing.assert_allclose(TabMRisk(folder).predict(validation), probability, rtol=0, atol=0)
    print(json.dumps(dict(protocol=protocol, seed=seed, selected_epoch=best_epoch,
                          seconds=config['seconds'], validation=config['validation'])), flush=True)
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--baseline', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--architecture', choices=('compact', 'official-default'), default='compact')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    architecture = dict(ARCHITECTURE)
    if args.architecture == 'official-default':
        architecture.update(n_blocks=3, d_block=512, dropout=0.1)
    manifest = json.loads((args.dataset / 'manifest.json').read_text())
    episode_sets = {s: {e['id'] if 'id' in e else e['episode'] for e in manifest['episodes'] if e['split'] == s}
                    for s in ('train', 'validation', 'test')}
    normal_sets = {s: {e['normal_seed'] for e in manifest['episodes'] if e['split'] == s}
                   for s in episode_sets}
    for groups in (episode_sets, normal_sets):
        for a, b in (('train', 'validation'), ('train', 'test'), ('validation', 'test')):
            assert groups[a].isdisjoint(groups[b])
    # Test rows are deliberately excluded before any fitting or selection.
    with (args.dataset / 'features.csv').open() as stream:
        rows = [r for r in csv.DictReader(stream) if r['split'] in ('train', 'validation')]
    spec = dict(version='tabm-frozen-features-v1', primary_seed=2718, seeds=[2718, 31415, 16180],
                dataset=str(args.dataset), dataset_sha256=digest(args.dataset / 'features.csv'),
                baseline=str(args.baseline), features=FEATURES, architecture=architecture,
                architecture_name=args.architecture,
                optimizer=dict(name='AdamW', lr=0.002, weight_decay=0.0003), batch_size=256,
                max_epochs=300, min_epochs=50, patience=35,
                selection='validation balanced accuracy at 0.5; validation log loss breaks ties',
                q_retrain_gate='primary-seed macro validation balanced accuracy exceeds frozen MLP',
                threshold=0.5, device='cpu', threads=2,
                packages={p: version(p) for p in ('tabm', 'torch', 'numpy', 'scikit-learn', 'joblib', 'matplotlib')},
                code_sha256={n: digest(Path(__file__).with_name(n)) for n in ('train_tabm.py', 'tabm_model.py')},
                test_used_for_selection=False)
    write_json(args.output / 'run-spec.json', spec)
    (args.output / 'source').mkdir()
    for name in spec['code_sha256']:
        (args.output / 'source' / name).write_bytes(Path(__file__).with_name(name).read_bytes())
    started = time.monotonic()
    configs, baseline = [], {}
    for protocol in FEATURES:
        train = [r for r in rows if r['protocol'] == protocol and r['split'] == 'train']
        validation = [r for r in rows if r['protocol'] == protocol and r['split'] == 'validation']
        old = joblib.load(args.baseline / f'{protocol}-train-mixed_full' / 'model.joblib')
        baseline[protocol] = metrics(np.array([int(r['label']) for r in validation]),
                                     old.predict_proba(matrix(validation, FEATURES[protocol]))[:, 1])
        for seed in spec['seeds']:
            configs.append(train_one(train, validation, protocol, seed, args.output / f'seed-{seed}' / protocol, architecture))
    old_mean = float(np.mean([m['balanced_accuracy'] for m in baseline.values()]))
    new_mean = float(np.mean([c['validation']['balanced_accuracy'] for c in configs if c['seed'] == spec['primary_seed']]))
    result = dict(wall_seconds=time.monotonic() - started, baseline_validation=baseline,
                  primary_macro_validation_balanced_accuracy=new_mean,
                  baseline_macro_validation_balanced_accuracy=old_mean,
                  q_retrain_gate_passed=new_mean > old_mean, test_evaluated=False,
                  models=[dict(path=f'seed-{c["seed"]}/{c["protocol"]}',
                               weights_sha256=digest(args.output / f'seed-{c["seed"]}' / c['protocol'] / 'weights.pt'))
                          for c in configs])
    write_json(args.output / 'completion.json', result)
    print(json.dumps(result, indent=2), flush=True)


if __name__ == '__main__':
    main()
