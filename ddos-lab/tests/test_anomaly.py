"""Check label-free fitting, cluster selection, thresholds and evaluation math."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

import joblib
import numpy as np

from anomaly import evaluate_anomaly as ev
from anomaly import train_anomaly as ta

FEATURE_COLUMNS = [
    'request_rate', 'burst_excess', 'requests_per_connection',
    'syn_rate', 'handshake_completion', 'syn_retransmission_ratio',
    'packet_rate', 'byte_rate',
]
SCHEMA = {
    'version': 'test-v2',
    'features': {
        'http': ['request_rate', 'burst_excess', 'requests_per_connection'],
        'syn': ['syn_rate', 'handshake_completion', 'syn_retransmission_ratio'],
        'udp': ['packet_rate', 'byte_rate', 'burst_excess'],
    },
}


def synthetic_rows(protocol, flip_labels=False, alter_test=False):
    rng = np.random.default_rng(7)
    rows = []
    for split, count in (('train', 30), ('validation', 10), ('test', 10)):
        for difficulty in (1, 2, 3):
            for label in (0, 1):
                for i in range(count):
                    if alter_test and split == 'test':
                        offset = 100.0
                    else:
                        offset = 0.0
                    base = rng.normal(5.0, 0.5) + (40.0 if label else 0.0) + offset
                    values = {
                        'request_rate': max(.01, base),
                        'burst_excess': max(0.0, rng.normal(0.2, 0.05)),
                        'requests_per_connection': max(.01, rng.normal(5.0, 0.5)),
                        'syn_rate': max(.01, rng.normal(4.0, 0.5) + (35.0 if label else 0.0) + offset),
                        'handshake_completion': float(rng.uniform(.0, 1.0)),
                        'syn_retransmission_ratio': float(rng.uniform(.0, .5)),
                        'packet_rate': max(.01, rng.normal(10.0, 1.0) + (80.0 if label else 0.0) + offset),
                        'byte_rate': max(.01, rng.normal(500.0, 50.0) + (5000.0 if label else 0.0) + offset),
                    }
                    effective_label = 1 - label if flip_labels else label
                    row = {
                        'episode': f'{protocol}-synthetic-d{difficulty}-{split}-r{i:02d}',
                        'split': split, 'protocol': protocol, 'difficulty': difficulty,
                        'ip': f'10.99.0.{20 + i}', 'window_end': 5 + i, 'label': effective_label,
                        'tail_attack_units': '' if effective_label == 0 else '100',
                    }
                    for column in FEATURE_COLUMNS:
                        row[column] = '' if column not in SCHEMA['features'][protocol] else values[column]
                    # Put the protocol's own features in all shared columns used by schema.
                    for column in SCHEMA['features'][protocol]:
                        row[column] = values[column]
                    if protocol == 'udp':
                        row['burst_excess'] = values['burst_excess']
                    rows.append(row)
    return rows


def write_dataset(root, rows):
    root.mkdir(parents=True)
    (root / 'feature-schema.json').write_text(json.dumps(SCHEMA), encoding='utf-8')
    (root / 'manifest.json').write_text(json.dumps({'preview_only': False}), encoding='utf-8')
    fields = ['episode', 'split', 'protocol', 'difficulty', 'ip', 'window_end', 'label',
              'tail_attack_units'] + FEATURE_COLUMNS
    with (root / 'features.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


class AnomalyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)

    def dataset(self, name, **options):
        rows = []
        for protocol in ('http', 'syn', 'udp'):
            rows.extend(synthetic_rows(protocol, **options))
        root = self.base / name
        write_dataset(root, rows)
        return root

    def test_fitting_ignores_labels_and_test_rows(self):
        a = self.dataset('a')
        flipped = self.dataset('b', flip_labels=True)
        changed_test = self.dataset('c', alter_test=True)
        outputs = []
        for root, name in ((a, 'out-a'), (flipped, 'out-b'), (changed_test, 'out-c')):
            outputs.append(ta.train(root, self.base / name, seed=11, methods=('kmeans', 'autoencoder'),
                                    regimes=('mixed',), ae_max_iter=20))
        for protocol in ('http', 'syn', 'udp'):
            first = joblib.load(outputs[0] / f'{protocol}-kmeans-mixed' / 'model.joblib')
            for other in outputs[1:]:
                loaded = joblib.load(other / f'{protocol}-kmeans-mixed' / 'model.joblib')
                self.assertEqual(first['anomaly_cluster'], loaded['anomaly_cluster'])
                np.testing.assert_allclose(first['kmeans'].cluster_centers_,
                                           loaded['kmeans'].cluster_centers_)
            first_ae = joblib.load(outputs[0] / f'{protocol}-autoencoder-mixed' / 'model.joblib')
            for other in outputs[1:]:
                loaded = joblib.load(other / f'{protocol}-autoencoder-mixed' / 'model.joblib')
                self.assertAlmostEqual(first_ae['threshold'], loaded['threshold'])
                np.testing.assert_allclose(first_ae['autoencoder'].coefs_[0],
                                           loaded['autoencoder'].coefs_[0])
            config = json.loads((outputs[0] / f'{protocol}-kmeans-mixed' / 'config.json').read_text())
            self.assertFalse(config['label_used_in_fit'])

    def test_kmeans_selects_high_rate_cluster_and_detects(self):
        rows = synthetic_rows('http')
        artifact = ta.fit_kmeans(ta.training_rows(rows, 'http', 'mixed'), 'http',
                                 SCHEMA['features']['http'], seed=3)
        means = artifact['cluster_rate_means_standardized']
        self.assertGreater(means[artifact['anomaly_cluster']],
                           means[1 - artifact['anomaly_cluster']])
        test = [r for r in rows if r['split'] == 'test']
        score, predicted = ta.score_kmeans(artifact, test, SCHEMA['features']['http'])
        y = np.array([r['label'] for r in test])
        self.assertGreater(float(predicted[y == 1].mean()), .9)
        self.assertLess(float(predicted[y == 0].mean()), .1)
        self.assertGreater(float(score[predicted == 1].mean()),
                           float(score[predicted == 0].mean()))

    def test_autoencoder_threshold_matches_predictions(self):
        rows = synthetic_rows('syn')
        artifact = ta.fit_autoencoder(ta.training_rows(rows, 'syn', 'mixed'), 'syn',
                                      SCHEMA['features']['syn'], seed=3, max_iter=50,
                                      quantile=.95)
        test = [r for r in rows if r['split'] == 'test']
        score, predicted = ta.score_autoencoder(artifact, test, SCHEMA['features']['syn'])
        np.testing.assert_array_equal(predicted, (score > artifact['threshold']).astype(int))

    def test_evaluate_writes_metrics_without_refitting(self):
        root = self.dataset('eval-data')
        trained = ta.train(root, self.base / 'models', seed=5, methods=('kmeans',),
                           regimes=('mixed', 'easy'), ae_max_iter=20)
        model_file = trained / 'http-kmeans-mixed' / 'model.joblib'
        before = model_file.read_bytes()
        output = ev.evaluate(trained, root, self.base / 'evaluation')
        self.assertEqual(before, model_file.read_bytes())
        evaluation = json.loads((output / 'evaluation.json').read_text(encoding='utf-8'))
        primary = [e for e in evaluation['models'] if e['dataset'] == 'primary']
        full = [e for e in primary if e['protocol'] == 'http' and e['regime'] == 'mixed'
                and e['test_difficulty'] == 'all'][0]
        self.assertGreater(full['attack_recall'], .9)
        self.assertLess(full['normal_false_positive_rate'], .1)
        self.assertIn('rule_p95', evaluation['baselines'])
        self.assertTrue((output / 'predictions.csv').exists())
        self.assertTrue((output / 'summary.csv').exists())

    def test_detection_metrics_known_values(self):
        value = ev.detection_metrics([0, 0, 1, 1], [0, 1, 1, 1], [.1, .8, .9, .6])
        self.assertEqual(value['confusion_matrix'], [[1, 1], [0, 2]])
        self.assertAlmostEqual(value['attack_recall'], 1.0)
        self.assertAlmostEqual(value['normal_false_positive_rate'], .5)
        self.assertAlmostEqual(value['roc_auc'], .75)


if __name__ == '__main__':
    unittest.main()
