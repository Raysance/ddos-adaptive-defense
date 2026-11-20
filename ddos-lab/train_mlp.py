"""Train three small MLPs under four matched-sample training regimes; never tune on test."""
import argparse
import copy
import csv
import hashlib
import json
import os
from pathlib import Path
import time
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
os.environ.setdefault('OMP_NUM_THREADS', '1')
import joblib
import numpy as np
import sklearn
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler, FunctionTransformer
from sklearn.pipeline import Pipeline
from sklearn.neural_network import MLPClassifier
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, precision_score, recall_score,
                             f1_score, roc_auc_score, confusion_matrix, log_loss)
from sklearn.utils.class_weight import compute_sample_weight
from mlp_common import FEATURES


def matrix(rows, features):
    return np.array([[float(r[f]) if r[f] else np.nan for f in features] for r in rows])


def metrics(y, probability):
    predicted = probability >= .5
    tn, fp, fn, tp = confusion_matrix(y, predicted, labels=[0, 1]).ravel()
    return {'samples': len(y), 'normal': int(tn + fp), 'attack': int(tp + fn),
            'accuracy': float(accuracy_score(y, predicted)),
            'balanced_accuracy': float(balanced_accuracy_score(y, predicted)),
            'precision': float(precision_score(y, predicted, zero_division=0)),
            'attack_recall': float(recall_score(y, predicted, zero_division=0)),
            'normal_false_positive_rate': float(fp / (fp + tn)) if fp + tn else None,
            'f1': float(f1_score(y, predicted, zero_division=0)),
            'roc_auc': float(roc_auc_score(y, probability)) if len(set(y)) == 2 else None,
            'confusion_matrix': [[int(tn), int(fp)], [int(fn), int(tp)]]}


def sample_rows(rows, per_class, level, seed):
    rng = np.random.default_rng(seed)
    chosen = []
    for label in (0, 1):
        if level == 'mixed':
            for difficulty in (1, 2, 3):
                group = [r for r in rows if int(r['label']) == label and int(r['difficulty']) == difficulty]
                n = per_class // 3 + int(difficulty <= per_class % 3)
                chosen.extend(group[i] for i in rng.choice(len(group), n, replace=False))
        else:
            group = [r for r in rows if int(r['label']) == label and int(r['difficulty']) == int(level)]
            chosen.extend(group[i] for i in rng.choice(len(group), per_class, replace=False))
    rng.shuffle(chosen)
    return chosen


def fit_one(train, validation, features, seed):
    x, y = matrix(train, features), np.array([int(r['label']) for r in train])
    xv, yv = matrix(validation, features), np.array([int(r['label']) for r in validation])
    preprocessing = Pipeline([('impute', SimpleImputer(strategy='median', keep_empty_features=True)),
                              ('log1p', FunctionTransformer(np.log1p)), ('scale', StandardScaler())])
    x = preprocessing.fit_transform(x)
    xv = preprocessing.transform(xv)
    model = MLPClassifier(hidden_layer_sizes=(32, 16), activation='relu', solver='adam',
                          alpha=.01, learning_rate_init=.003, batch_size=min(64, len(y)),
                          max_iter=1, shuffle=True, random_state=seed)
    best, best_key, stale = None, (-1, -float('inf')), 0
    history = []
    for epoch in range(1, 301):
        model.partial_fit(x, y, classes=np.array([0, 1]), sample_weight=compute_sample_weight('balanced', y))
        probabilities = model.predict_proba(xv)[:, 1]
        score = balanced_accuracy_score(yv, probabilities >= .5)
        loss = log_loss(yv, probabilities, labels=[0, 1])
        history.append({'epoch': epoch, 'validation_balanced_accuracy': float(score), 'validation_log_loss': float(loss)})
        key = (float(score), -float(loss))
        if key > best_key:
            best_key = key
            best = copy.deepcopy(model)
            best_epoch = epoch
            stale = 0
        else:
            stale += 1
        if epoch >= 50 and stale >= 35:
            break
    return Pipeline([('preprocessing', preprocessing), ('mlp', best)]), history, best_epoch


def bootstrap_interval(rows, probability, seed=47):
    """Resample paired scenario/repetition blocks; their normal plans repeat across levels."""
    def block(row):
        fields = row['episode'].split('-')
        return '-'.join(fields[:-2] + fields[-1:])
    episodes = sorted({block(r) for r in rows})
    y = np.array([int(r['label']) for r in rows])
    indices = {ep: np.array([i for i, r in enumerate(rows) if block(r) == ep]) for ep in episodes}
    rng = np.random.default_rng(seed)
    samples = []
    for _ in range(400):
        chosen = np.concatenate([indices[ep] for ep in rng.choice(episodes, len(episodes), replace=True)])
        if len(set(y[chosen])) == 2:
            pred = probability[chosen] >= .5
            samples.append([accuracy_score(y[chosen], pred), recall_score(y[chosen], pred, zero_division=0),
                            float(np.mean(pred[y[chosen] == 0]))])
    q = np.quantile(samples, [.025, .975], axis=0)
    return {key: q[:, i].tolist() for i, key in enumerate(['accuracy', 'attack_recall', 'normal_false_positive_rate'])}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('dataset')
    p.add_argument('--output', required=True)
    p.add_argument('--seed', type=int, default=2718)
    a = p.parse_args()
    root, output = Path(a.dataset), Path(a.output)
    manifest = json.loads((root / 'manifest.json').read_text())
    if manifest.get('preview_only'):
        p.error('Preview traffic checks are not a train/validation/test dataset')
    output.mkdir(parents=True, exist_ok=False)
    rows = list(csv.DictReader((root / 'features.csv').open()))
    schema_path = root / 'feature-schema.json'
    schema = json.loads(schema_path.read_text()) if schema_path.exists() else {
        'version': 'v1-peak-mean',
        'features': {p: ['burst_ratio' if f == 'burst_excess' else f for f in fs]
                     for p, fs in FEATURES.items()}}
    splits = {s: {r['episode'] for r in rows if r['split'] == s} for s in ('train', 'validation', 'test')}
    assert all(splits.values())
    assert not (splits['train'] & splits['test'] or splits['train'] & splits['validation'] or splits['validation'] & splits['test'])
    seeds = {s: {p['normal_seed'] for p in manifest['episodes'] if p['split'] == s} for s in splits}
    assert not (seeds['train'] & seeds['test'] or seeds['train'] & seeds['validation'] or seeds['test'] & seeds['validation'])
    evaluation, predictions, configs = [], [], []
    total_started = time.monotonic()
    for protocol, features in schema['features'].items():
        data = [r for r in rows if r['protocol'] == protocol]
        train = [r for r in data if r['split'] == 'train']
        test = [r for r in data if r['split'] == 'test']
        per_class = min(sum(int(r['label']) == y and int(r['difficulty']) == d for r in train)
                        for y in (0, 1) for d in (1, 2, 3))
        if per_class < 40:
            raise RuntimeError(f'Insufficient independent collection for {protocol}: {per_class}')
        xt, yt = matrix(test, features), np.array([int(r['label']) for r in test])
        for regime in ('1', '2', '3', 'mixed', 'mixed_full'):
            started = time.monotonic()
            selected = train if regime == 'mixed_full' else sample_rows(train, per_class, regime, a.seed)
            validation = [r for r in data if r['split'] == 'validation' and
                          (regime in ('mixed', 'mixed_full') or int(r['difficulty']) == int(regime))]
            model, history, epoch = fit_one(selected, validation, features, a.seed)
            probability = model.predict_proba(xt)[:, 1]
            name = f'{protocol}-train-{regime}'
            folder = output / name
            folder.mkdir()
            joblib.dump(model, folder / 'model.joblib', compress=3)
            network = model.named_steps['mlp']
            pre = model.named_steps['preprocessing']
            np.savez_compressed(folder / 'weights.npz',
                                **{f'W{i}': w for i, w in enumerate(network.coefs_)},
                                **{f'b{i}': b for i, b in enumerate(network.intercepts_)},
                                impute=pre.named_steps['impute'].statistics_,
                                mean=pre.named_steps['scale'].mean_, scale=pre.named_steps['scale'].scale_)
            config = {'protocol': protocol, 'training_regime': regime, 'features': features,
                      'feature_version': schema['version'],
                      'architecture': [3, 32, 16, 1], 'activation': 'ReLU / sigmoid', 'threshold': .5,
                      'preprocessing': 'training-only median imputation -> log1p -> StandardScaler',
                      'training_samples': len(selected), 'samples_per_class': per_class if regime != 'mixed_full' else None,
                      'training_class_counts': {str(y): sum(int(r['label']) == y for r in selected) for y in (0, 1)},
                      'sample_weight': 'balanced',
                      'validation_samples': len(validation), 'selected_epoch': epoch,
                      'seed': a.seed, 'sklearn': sklearn.__version__, 'seconds': round(time.monotonic() - started, 3),
                      'dataset_sha256': hashlib.sha256((root / 'features.csv').read_bytes()).hexdigest()}
            (folder / 'config.json').write_text(json.dumps(config, indent=2))
            (folder / 'training-history.json').write_text(json.dumps(history, indent=2))
            (folder / 'training-row-ids.json').write_text(json.dumps(
                [{'episode': r['episode'], 'ip': r['ip'], 'window_end': r['window_end']} for r in selected], indent=2))
            configs.append(config)
            for level in ('all', '1', '2', '3'):
                index = np.array([i for i, r in enumerate(test) if level == 'all' or r['difficulty'] == level])
                values = metrics(yt[index], probability[index])
                units = np.array([float(test[i]['tail_attack_units']) for i in index])
                values['attack_volume_recognition'] = float(np.sum(units * (probability[index] >= .5)) / units.sum()) if units.sum() else None
                values['attack_volume_units'] = 'IP_bytes' if protocol == 'udp' else 'raw_SYN_packets' if protocol == 'syn' else 'HTTP_requests'
                values.update(protocol=protocol, training_regime=regime, test_difficulty=level)
                if level == 'all':
                    values['paired_episode_bootstrap_95ci'] = bootstrap_interval(test, probability)
                    values['independent_normal_scenario_blocks'] = len({'-'.join(r['episode'].split('-')[:-2] + r['episode'].split('-')[-1:]) for r in test})
                evaluation.append(values)
            for r, prob in zip(test, probability):
                predictions.append({k: r[k] for k in ('episode', 'protocol', 'difficulty', 'ip', 'window_end', 'label', 'tail_attack_units', 'tail_total_units')}
                                   | {'training_regime': regime, 'risk': float(prob), 'prediction': int(prob >= .5)})
            print(json.dumps({'model': name, 'train_rows': len(selected), 'epoch': epoch,
                              'seconds': config['seconds'], 'test': evaluation[-4]}, ensure_ascii=False), flush=True)
        # Transparent scalar-rate baseline, selected on validation only.
        validation = [r for r in data if r['split'] == 'validation']
        v = matrix(validation, features)[:, 0]
        vy = np.array([int(r['label']) for r in validation])
        candidates = np.unique(np.r_[0, np.quantile(v, np.linspace(0, 1, 201)), v.max() + 1])
        threshold = max(candidates, key=lambda t: balanced_accuracy_score(vy, v >= t))
        rate_pred = (xt[:, 0] >= threshold).astype(float)
        values = metrics(yt, rate_pred)
        values.update(protocol=protocol, training_regime='rate_threshold', test_difficulty='all', threshold=float(threshold))
        evaluation.append(values)
    (output / 'evaluation.json').write_text(json.dumps(evaluation, ensure_ascii=False, indent=2))
    (output / 'run.json').write_text(json.dumps({'wall_seconds': time.monotonic() - total_started,
                                                'models': configs, 'split_episode_counts': {s: len(v) for s, v in splits.items()}}, indent=2))
    with (output / 'predictions.csv').open('w', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(predictions[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(predictions)


if __name__ == '__main__':
    main()
