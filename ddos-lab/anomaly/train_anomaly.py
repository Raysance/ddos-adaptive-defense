"""Fit unsupervised anomaly detectors (K-Means and an AutoEncoder) per protocol.

Fitting reads only feature columns from the training split. It never reads the
`label`, `split` test/validation rows, `difficulty` (except to select the
`easy` training regime) or any other evaluation column. Labels and difficulty
are read later by evaluate_anomaly.py after the models are frozen.
"""
import argparse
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
from sklearn.cluster import KMeans
from sklearn.impute import SimpleImputer
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from mlp_common import FEATURES

PROTOCOLS = ('http', 'syn', 'udp')
METHODS = ('kmeans', 'autoencoder')
REGIMES = ('mixed', 'easy')
RATE_FEATURE = {'http': 'request_rate', 'syn': 'syn_rate', 'udp': 'packet_rate'}
CLUSTERS = 2


def matrix(rows, features):
    return np.array([[float(r[f]) if r.get(f, '') not in ('', None) else np.nan for f in features]
                     for r in rows], dtype=float)


def preprocessing():
    return Pipeline([
        ('impute', SimpleImputer(strategy='median', keep_empty_features=True)),
        ('log1p', FunctionTransformer(np.log1p)),
        ('scale', StandardScaler()),
    ])


def feature_schema(root):
    """Return (features_by_protocol, version); mirrors mlp/train_mlp.py fallback."""
    path = Path(root) / 'feature-schema.json'
    if path.exists():
        schema = json.loads(path.read_text(encoding='utf-8'))
        return schema['features'], schema.get('version')
    legacy = {
        'version': 'v1-peak-mean',
        'features': {p: ['burst_ratio' if f == 'burst_excess' else f for f in fs]
                     for p, fs in FEATURES.items()},
    }
    return legacy['features'], legacy['version']


def training_rows(rows, protocol, regime):
    """Unlabeled training rows for one protocol and regime (never reads label)."""
    if regime not in REGIMES:
        raise ValueError(f'Unknown regime: {regime}')
    selected = [r for r in rows if r['protocol'] == protocol and r['split'] == 'train']
    if regime == 'easy':
        selected = [r for r in selected if int(r['difficulty']) == 1]
    if not selected:
        raise RuntimeError(f'No training rows for {protocol}/{regime}')
    return selected


def fit_kmeans(train_rows, protocol, features, seed):
    rate = RATE_FEATURE[protocol]
    if rate not in features:
        raise ValueError(f'{protocol}: rate feature {rate} missing from schema')
    x = matrix(train_rows, features)
    pre = preprocessing().fit(x)
    xs = pre.transform(x)
    model = KMeans(n_clusters=CLUSTERS, n_init=20, random_state=seed).fit(xs)
    rate_index = list(features).index(rate)
    # Unlabeled cluster-to-anomaly rule declared before evaluation: the cluster
    # with the higher standardized mean of the protocol's rate feature is the
    # high-rate anomaly cluster. No label or test row is consulted.
    rate_means = model.cluster_centers_[:, rate_index]
    anomaly_cluster = int(np.argmax(rate_means))
    return {
        'method': 'kmeans', 'protocol': protocol, 'features': list(features),
        'preprocessing': pre, 'kmeans': model,
        'anomaly_cluster': anomaly_cluster,
        'rate_feature': rate, 'rate_feature_index': rate_index,
        'cluster_rate_means_standardized': [float(v) for v in rate_means],
        'cluster_sizes_train': [int((model.labels_ == c).sum()) for c in range(CLUSTERS)],
    }


def score_kmeans(artifact, rows, features):
    if list(features) != list(artifact['features']):
        raise ValueError('Feature schema differs from the frozen model')
    x = matrix(rows, features)
    xs = artifact['preprocessing'].transform(x)
    clusters = artifact['kmeans'].predict(xs)
    normal_cluster = 1 - artifact['anomaly_cluster']
    normal_center = artifact['kmeans'].cluster_centers_[normal_cluster]
    score = np.linalg.norm(xs - normal_center, axis=1)
    predicted = (clusters == artifact['anomaly_cluster']).astype(int)
    return score, predicted


def fit_autoencoder(train_rows, protocol, features, seed, max_iter, quantile):
    x = matrix(train_rows, features)
    pre = preprocessing().fit(x)
    xs = pre.transform(x)
    model = MLPRegressor(
        hidden_layer_sizes=(8, 2, 8), activation='relu', solver='adam',
        alpha=1e-3, batch_size=min(64, len(xs)), learning_rate_init=3e-3,
        max_iter=max_iter, shuffle=True, random_state=seed, tol=1e-5,
        n_iter_no_change=20,
    )
    model.fit(xs, xs)
    scores = np.mean((model.predict(xs) - xs) ** 2, axis=1)
    threshold = float(np.quantile(scores, quantile))
    return {
        'method': 'autoencoder', 'protocol': protocol, 'features': list(features),
        'preprocessing': pre, 'autoencoder': model,
        'threshold': threshold, 'threshold_quantile': float(quantile),
        'training_score_quantiles': [float(v) for v in np.quantile(scores, [.5, .9, .95, .99])],
    }


def score_autoencoder(artifact, rows, features):
    if list(features) != list(artifact['features']):
        raise ValueError('Feature schema differs from the frozen model')
    x = matrix(rows, features)
    xs = artifact['preprocessing'].transform(x)
    reconstruction = artifact['autoencoder'].predict(xs)
    score = np.mean((reconstruction - xs) ** 2, axis=1)
    predicted = (score > artifact['threshold']).astype(int)
    return score, predicted


def train(root, output, *, seed=2718, methods=METHODS, regimes=REGIMES,
          ae_max_iter=300, ae_quantile=.95):
    root, output = Path(root), Path(output)
    manifest_path = root / 'manifest.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        if manifest.get('preview_only'):
            raise ValueError('Preview traffic checks are not a train/validation/test dataset')
    features_by_protocol, version = feature_schema(root)
    with (root / 'features.csv').open(encoding='utf-8') as stream:
        rows = list(csv.DictReader(stream))
    dataset_sha = hashlib.sha256((root / 'features.csv').read_bytes()).hexdigest()
    output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    models = []
    for protocol in PROTOCOLS:
        features = features_by_protocol[protocol]
        for regime in regimes:
            selected = training_rows(rows, protocol, regime)
            for method in methods:
                t0 = time.monotonic()
                if method == 'kmeans':
                    artifact = fit_kmeans(selected, protocol, features, seed)
                    parameters = {
                        'algorithm': 'KMeans', 'n_clusters': CLUSTERS, 'n_init': 20,
                        'anomaly_cluster_rule': f'higher standardized mean of {RATE_FEATURE[protocol]}',
                    }
                elif method == 'autoencoder':
                    artifact = fit_autoencoder(selected, protocol, features, seed,
                                               ae_max_iter, ae_quantile)
                    parameters = {
                        'algorithm': 'MLPRegressor autoencoder', 'hidden_layer_sizes': [8, 2, 8],
                        'alpha': 1e-3, 'learning_rate_init': 3e-3, 'max_iter': ae_max_iter,
                        'threshold_rule': f'reconstruction MSE > training score quantile {ae_quantile}',
                    }
                else:
                    raise ValueError(f'Unknown method: {method}')
                folder = output / f'{protocol}-{method}-{regime}'
                folder.mkdir()
                joblib.dump(artifact, folder / 'model.joblib', compress=3)
                config = {
                    'protocol': protocol, 'method': method, 'regime': regime,
                    'regime_rule': 'all train rows' if regime == 'mixed' else 'train difficulty 1 only',
                    'features': list(features), 'feature_version': version,
                    'training_rows': len(selected), 'seed': seed,
                    'label_used_in_fit': False, 'parameters': parameters,
                    'sklearn': sklearn.__version__,
                    'seconds': round(time.monotonic() - t0, 3),
                    'dataset_sha256': dataset_sha,
                }
                (folder / 'config.json').write_text(
                    json.dumps(config, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
                models.append({'name': folder.name, **config})
                print(json.dumps({'model': folder.name, 'training_rows': len(selected),
                                  'seconds': config['seconds']}, ensure_ascii=False), flush=True)
    (output / 'run.json').write_text(json.dumps({
        'wall_seconds': round(time.monotonic() - started, 3),
        'dataset': str(root), 'dataset_sha256': dataset_sha,
        'models': models,
    }, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset', type=Path)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--seed', type=int, default=2718)
    p.add_argument('--methods', nargs='+', choices=METHODS, default=list(METHODS))
    p.add_argument('--regimes', nargs='+', choices=REGIMES, default=list(REGIMES))
    p.add_argument('--ae-max-iter', type=int, default=300)
    p.add_argument('--ae-quantile', type=float, default=.95)
    a = p.parse_args()
    if a.output.exists():
        p.error(f'输出目录已存在：{a.output}')
    train(a.dataset, a.output, seed=a.seed, methods=tuple(a.methods), regimes=tuple(a.regimes),
          ae_max_iter=a.ae_max_iter, ae_quantile=a.ae_quantile)
    print(a.output)


if __name__ == '__main__':
    main()
