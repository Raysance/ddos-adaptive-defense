"""Evaluate frozen unsupervised detectors on held-out windows.

The label column is read only in this module, after models are frozen. Models
are never refitted here; difficulty is used only to split the reported test
subsets (including the easy-trained -> hard-tested "unknown attack" check).
"""
import argparse
import csv
import json
from pathlib import Path
import time

import joblib
import numpy as np
import sklearn
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, confusion_matrix,
                             f1_score, precision_score, recall_score, roc_auc_score,
                             silhouette_score)

from anomaly import train_anomaly as ta
from mlp.naive_rules import calibrate_normal_p95, predict_rule

PROTOCOLS = ('http', 'syn', 'udp')
LEVELS = ('all', '1', '2', '3')
SUMMARY_FIELDS = [
    'protocol', 'method', 'regime', 'dataset', 'test_difficulty', 'samples',
    'normal', 'attack', 'accuracy', 'balanced_accuracy', 'precision',
    'attack_recall', 'normal_false_positive_rate', 'f1', 'roc_auc',
    'volume_recognition', 'score_mean_normal', 'score_mean_attack', 'threshold',
]


def load_dataset(dataset):
    dataset = Path(dataset)
    manifest_path = dataset / 'manifest.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        if manifest.get('preview_only'):
            raise ValueError(f'Preview dataset cannot be evaluated: {dataset}')
    features_by_protocol, version = ta.feature_schema(dataset)
    with (dataset / 'features.csv').open(encoding='utf-8') as stream:
        rows = list(csv.DictReader(stream))
    return rows, features_by_protocol, version


def detection_metrics(y, predicted, score):
    y, predicted, score = np.asarray(y), np.asarray(predicted), np.asarray(score)
    tn, fp, fn, tp = confusion_matrix(y, predicted, labels=[0, 1]).ravel()
    both = len(set(y.tolist())) == 2
    return {
        'samples': int(len(y)), 'normal': int(tn + fp), 'attack': int(tp + fn),
        'accuracy': float(accuracy_score(y, predicted)),
        'balanced_accuracy': float(balanced_accuracy_score(y, predicted)),
        'precision': float(precision_score(y, predicted, zero_division=0)),
        'attack_recall': float(recall_score(y, predicted, zero_division=0)),
        'normal_false_positive_rate': float(fp / (fp + tn)) if fp + tn else None,
        'f1': float(f1_score(y, predicted, zero_division=0)),
        'roc_auc': float(roc_auc_score(y, score)) if both else None,
        'confusion_matrix': [[int(tn), int(fp)], [int(fn), int(tp)]],
    }


def volume_coverage(rows, predicted):
    units = np.array([float(r['tail_attack_units']) if r.get('tail_attack_units') else 0.0 for r in rows])
    total = float(units.sum())
    return float(np.sum(units * np.asarray(predicted, dtype=float)) / total) if total > 0 else None


def level_index(rows, level):
    if level == 'all':
        return np.arange(len(rows))
    return np.array([i for i, r in enumerate(rows) if int(r['difficulty']) == int(level)])


def evaluate_scores(artifact, config, rows):
    if config['method'] == 'kmeans':
        return ta.score_kmeans(artifact, rows, config['features'])
    if config['method'] == 'autoencoder':
        return ta.score_autoencoder(artifact, rows, config['features'])
    raise ValueError(f"Unknown method: {config['method']}")


def model_entries(config, artifact, rows_by_dataset):
    features = config['features']
    entries, prediction_rows = [], []
    for dataset_name, rows_all, split in rows_by_dataset:
        rows = [r for r in rows_all if r['protocol'] == config['protocol']]
        if split is not None:
            rows = [r for r in rows if r['split'] == split]
        if not rows:
            continue
        score, predicted = evaluate_scores(artifact, config, rows)
        y = np.array([int(r['label']) for r in rows])
        for level in LEVELS:
            idx = level_index(rows, level)
            if len(idx) == 0:
                continue
            metrics = detection_metrics(y[idx], predicted[idx], score[idx])
            entry = {
                'protocol': config['protocol'], 'method': config['method'],
                'regime': config['regime'], 'dataset': dataset_name,
                'test_difficulty': level,
                'volume_recognition': volume_coverage([rows[i] for i in idx], predicted[idx]),
                'score_mean_normal': (float(score[idx][y[idx] == 0].mean())
                                      if (y[idx] == 0).any() else None),
                'score_mean_attack': (float(score[idx][y[idx] == 1].mean())
                                      if (y[idx] == 1).any() else None),
                **metrics,
            }
            if config['method'] == 'kmeans':
                entry['anomaly_cluster'] = artifact['anomaly_cluster']
                entry['cluster_rate_means_standardized'] = artifact['cluster_rate_means_standardized']
            else:
                entry['threshold'] = artifact['threshold']
                entry['threshold_quantile'] = artifact['threshold_quantile']
            entries.append(entry)
        if dataset_name == 'primary':
            for r, value, label in zip(rows, score, predicted):
                prediction_rows.append({
                    'protocol': config['protocol'], 'method': config['method'],
                    'regime': config['regime'], 'episode': r['episode'],
                    'difficulty': r['difficulty'], 'ip': r['ip'],
                    'window_end': r['window_end'], 'label': r['label'],
                    'tail_attack_units': r.get('tail_attack_units', ''),
                    'anomaly_score': float(value), 'predicted': int(label),
                })
    return entries, prediction_rows


def unsupervised_statistics(config, artifact, rows, predicted):
    if config['method'] != 'kmeans':
        return None
    xs = artifact['preprocessing'].transform(ta.matrix(rows, config['features']))
    clusters = artifact['kmeans'].predict(xs)
    stats = {
        'protocol': config['protocol'], 'method': config['method'],
        'regime': config['regime'], 'dataset': 'primary',
        'predicted_anomaly_windows': int(np.sum(predicted)),
        'predicted_normal_windows': int(len(predicted) - np.sum(predicted)),
        'cluster_sizes': [int((clusters == c).sum()) for c in range(ta.CLUSTERS)],
    }
    if len(set(clusters.tolist())) == 2 and len(xs) > 2:
        sample = min(2000, len(xs))
        stats['silhouette_sample_size'] = sample
        stats['silhouette'] = float(silhouette_score(xs, clusters, sample_size=sample, random_state=0))
    return stats


def rule_baselines(primary_rows, rows_by_dataset):
    entries = []
    for protocol in PROTOCOLS:
        rule = calibrate_normal_p95(primary_rows, protocol)
        for dataset_name, rows_all, split in rows_by_dataset:
            rows = [r for r in rows_all if r['protocol'] == protocol]
            if split is not None:
                rows = [r for r in rows if r['split'] == split]
            if not rows:
                continue
            predicted = np.array(predict_rule(rows, rule), dtype=int)
            score = np.array([float(r[rule['feature']]) for r in rows])
            y = np.array([int(r['label']) for r in rows])
            for level in LEVELS:
                idx = level_index(rows, level)
                if len(idx) == 0:
                    continue
                entries.append({
                    'protocol': protocol, 'method': 'rule_p95', 'regime': 'naive_p95',
                    'dataset': dataset_name, 'test_difficulty': level,
                    'volume_recognition': volume_coverage([rows[i] for i in idx], predicted[idx]),
                    'threshold': rule['threshold'], 'feature': rule['feature'],
                    **detection_metrics(y[idx], predicted[idx], score[idx]),
                })
    return entries


def mlp_baseline(primary_rows, predictions_path):
    """Score the frozen supervised MLP on the same primary test rows."""
    by_key = {}
    with Path(predictions_path).open(newline='', encoding='utf-8') as stream:
        for row in csv.DictReader(stream):
            if row.get('training_regime') != 'mixed_full':
                continue
            key = (row['episode'], row['protocol'], row['ip'], row['window_end'])
            by_key[key] = row
    entries = []
    for protocol in PROTOCOLS:
        rows = [r for r in primary_rows if r['protocol'] == protocol and r['split'] == 'test']
        keys = [(r['episode'], r['protocol'], r['ip'], r['window_end']) for r in rows]
        matched = [i for i, key in enumerate(keys) if key in by_key]
        if len(matched) != len(rows):
            raise ValueError(f'MLP predictions do not cover test rows for {protocol}: '
                             f'{len(matched)}/{len(rows)}')
        chosen = [rows[i] for i in matched]
        risk = np.array([float(by_key[keys[i]]['risk']) for i in matched])
        predicted = np.array([int(by_key[keys[i]]['prediction']) for i in matched])
        y = np.array([int(r['label']) for r in chosen])
        for level in LEVELS:
            idx = level_index(chosen, level)
            if len(idx) == 0:
                continue
            entries.append({
                'protocol': protocol, 'method': 'mlp_supervised', 'regime': 'mixed_full',
                'dataset': 'primary', 'test_difficulty': level,
                'volume_recognition': volume_coverage([chosen[i] for i in idx], predicted[idx]),
                **detection_metrics(y[idx], predicted[idx], risk[idx]),
            })
    return entries


def evaluate(model_dir, dataset, output, *, holdout=None, mlp_predictions=None):
    model_dir, dataset, output = Path(model_dir), Path(dataset), Path(output)
    primary_rows, _, _ = load_dataset(dataset)
    rows_by_dataset = [('primary', primary_rows, 'test')]
    if holdout:
        holdout_rows, _, _ = load_dataset(holdout)
        rows_by_dataset.append(('holdout', holdout_rows, None))
    output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    models, predictions, unsupervised = [], [], []

    folders = sorted(p for p in model_dir.iterdir() if p.is_dir() and (p / 'config.json').exists())
    if not folders:
        raise ValueError(f'No frozen models found in {model_dir}')
    for folder in folders:
        config = json.loads((folder / 'config.json').read_text(encoding='utf-8'))
        artifact = joblib.load(folder / 'model.joblib')
        entries, prediction_rows = model_entries(config, artifact, rows_by_dataset)
        models.extend(entries)
        predictions.extend(prediction_rows)
        primary_test = [r for r in primary_rows
                        if r['protocol'] == config['protocol'] and r['split'] == 'test']
        if config['method'] == 'kmeans' and primary_test:
            score, predicted = evaluate_scores(artifact, config, primary_test)
            stats = unsupervised_statistics(config, artifact, primary_test, predicted)
            if stats:
                unsupervised.append(stats)
        print(json.dumps({'model': folder.name, 'entries': len(entries)}, ensure_ascii=False),
              flush=True)

    baselines = {'rule_p95': rule_baselines(primary_rows, rows_by_dataset)}
    if mlp_predictions:
        baselines['mlp_supervised'] = mlp_baseline(primary_rows, mlp_predictions)
    else:
        baselines['mlp_supervised'] = []

    evaluation = {
        'models': models, 'baselines': baselines, 'unsupervised': unsupervised,
        'datasets': {'primary': str(dataset), 'holdout': str(holdout) if holdout else None},
        'mlp_predictions': str(mlp_predictions) if mlp_predictions else None,
        'sklearn': sklearn.__version__, 'seconds': round(time.monotonic() - started, 3),
    }
    (output / 'evaluation.json').write_text(
        json.dumps(evaluation, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    with (output / 'predictions.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(predictions[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(predictions)
    flat = models + baselines['rule_p95'] + baselines['mlp_supervised']
    with (output / 'summary.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=SUMMARY_FIELDS, extrasaction='ignore',
                                lineterminator='\n')
        writer.writeheader()
        writer.writerows(flat)
    (output / 'run.json').write_text(json.dumps({
        'models': len(folders), 'entries': len(models), 'predictions': len(predictions),
        'seconds': evaluation['seconds'],
    }, indent=2) + '\n', encoding='utf-8')
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('model_dir', type=Path)
    p.add_argument('--dataset', type=Path, required=True)
    p.add_argument('--holdout', type=Path)
    p.add_argument('--mlp-predictions', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists():
        p.error(f'输出目录已存在：{a.output}')
    evaluate(a.model_dir, a.dataset, a.output, holdout=a.holdout,
             mlp_predictions=a.mlp_predictions)
    print(a.output)


if __name__ == '__main__':
    main()
