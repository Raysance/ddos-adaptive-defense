"""Evaluate already-frozen TabM checkpoints; never select a model from these results."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import time

import joblib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from sklearn.metrics import roc_curve
import torch

from mlp_common import FEATURES
from tabm_trial.tabm_model import TabMRisk, matrix
from mlp.train_mlp import metrics
from tabm_trial.train_tabm import digest, write_json


def median_batch_ms(function, repeats=30):
    for _ in range(3):
        function()
    durations = []
    for _ in range(repeats):
        start = time.perf_counter()
        function()
        durations.append(1000 * (time.perf_counter() - start))
    return float(np.median(durations))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--models', type=Path, required=True)
    p.add_argument('--long-dataset', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    torch.set_num_threads(2)
    spec = json.loads((a.models / 'run-spec.json').read_text())
    completion = json.loads((a.models / 'completion.json').read_text())
    for model in completion['models']:
        assert digest(a.models / model['path'] / 'weights.pt') == model['weights_sha256']
    assert digest(Path(spec['dataset']) / 'features.csv') == spec['dataset_sha256']
    result, curves, saved, inference = {}, {}, [], {}
    started = time.monotonic()
    for dataset_name, folder in [('original_test', Path(spec['dataset'])), ('long180_test', a.long_dataset)]:
        with (folder / 'features.csv').open() as stream:
            rows = [r for r in csv.DictReader(stream) if r['split'] == 'test']
        manifest = json.loads((folder / 'manifest.json').read_text())
        blocks = {e['episode']: e['normal_seed'] for e in manifest['episodes']}
        result[dataset_name] = dict(features_sha256=digest(folder / 'features.csv'), protocols={})
        for protocol, features in FEATURES.items():
            data = [r for r in rows if r['protocol'] == protocol]
            y = np.array([int(r['label']) for r in data])
            old = joblib.load(Path(spec['baseline']) / f'{protocol}-train-mixed_full' / 'model.joblib')
            probabilities = {'MLP': old.predict_proba(matrix(data, features))[:, 1]}
            probabilities.update({f'TabM_{seed}': TabMRisk(a.models / f'seed-{seed}' / protocol).predict(data)
                                  for seed in spec['seeds']})
            if dataset_name == 'original_test':
                primary = TabMRisk(a.models / f'seed-{spec["primary_seed"]}' / protocol)
                batch = data[:32]
                inference[protocol] = dict(batch_rows=len(batch), includes_preprocessing=True,
                    feature_extraction_included=False, pytorch_cpu_threads=2,
                    mlp_median_ms=median_batch_ms(lambda: old.predict_proba(matrix(batch, features))),
                    tabm_median_ms=median_batch_ms(lambda: primary.predict(batch)))
            reports = {}
            for name, probability in probabilities.items():
                values = metrics(y, probability)
                values['by_difficulty'] = {}
                values['by_normal_seed_block'] = {}
                for key, ids in [('by_difficulty', [int(r['difficulty']) for r in data]),
                                 ('by_normal_seed_block', [blocks[r['episode']] for r in data])]:
                    ids = np.array(ids)
                    for group in sorted(set(ids)):
                        selected = ids == group
                        values[key][str(group)] = metrics(y[selected], probability[selected])
                reports[name] = values
                if name in ('MLP', f'TabM_{spec["primary_seed"]}'):
                    curves[(dataset_name, protocol, name)] = roc_curve(y, probability)
                saved.extend({k: r[k] for k in ('episode', 'protocol', 'difficulty', 'ip', 'window_end', 'label')} |
                             dict(dataset=dataset_name, model=name, risk=float(v)) for r, v in zip(data, probability))
            result[dataset_name]['protocols'][protocol] = reports
            print(json.dumps(dict(dataset=dataset_name, protocol=protocol,
                                  metrics={n: {k: v[k] for k in ('attack_recall', 'normal_false_positive_rate', 'roc_auc')}
                                           for n, v in reports.items()})), flush=True)
    # Reproduce the archived primary baseline before interpreting any improvement.
    expected = {'http': [[283, 92], [73, 318]], 'syn': [[689, 0], [8, 360]], 'udp': [[349, 50], [45, 335]]}
    for protocol in FEATURES:
        assert result['original_test']['protocols'][protocol]['MLP']['confusion_matrix'] == expected[protocol]
    write_json(a.output / 'summary.json', dict(results=result, primary_seed=spec['primary_seed'], threshold=.5,
               wall_seconds=time.monotonic() - started, frozen_completion_sha256=digest(a.models / 'completion.json'),
               selection_from_test=False, reused_test_sets=True, inference_32_rows=inference,
               limitation='Previously inspected synthetic lab holdouts; this is a controlled ablation, not a new blind benchmark.'))
    with gzip.open(a.output / 'predictions.csv.gz', 'wt', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(saved[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(saved)
    colors = dict(http='#7A62B6', syn='#2E8B6D', udp='#C65A67')
    plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10, 'axes.spines.top': False,
                         'axes.spines.right': False, 'pdf.fonttype': 42})
    fig, axes = plt.subplots(2, 3, figsize=(11, 6.4), sharex=True, sharey=True, layout='constrained')
    for row, dataset in enumerate(('original_test', 'long180_test')):
        for col, protocol in enumerate(FEATURES):
            ax = axes[row, col]
            for name, style, label in [('MLP', '--', 'MLP'), (f'TabM_{spec["primary_seed"]}', '-', 'TabM')]:
                fpr, tpr, thresholds = curves[(dataset, protocol, name)]
                m = result[dataset]['protocols'][protocol][name]
                ax.plot(100*fpr, 100*tpr, style, color=colors[protocol], lw=2,
                        label=f'{label}  AUC {m["roc_auc"]:.3f}')
                ax.scatter(100*m['normal_false_positive_rate'], 100*m['attack_recall'],
                           marker='o' if label == 'TabM' else 's', color=colors[protocol], s=22, zorder=4)
            ax.plot([0, 100], [0, 100], color='#D9D9E0', lw=.8)
            ax.set(xlim=(0, 100), ylim=(0, 100), title=f'{protocol.upper()} · {"16 s" if row == 0 else "180 s"}')
            ax.grid(alpha=.12)
            ax.legend(loc='lower right', frameon=False, fontsize=9)
            if row == 1: ax.set_xlabel('Normal false positive rate (%)')
            if col == 0: ax.set_ylabel('Attack recall (%)')
    fig.savefig(a.output / 'roc-comparison.png', dpi=200)
    fig.savefig(a.output / 'roc-comparison.pdf')
    plt.close(fig)


if __name__ == '__main__':
    main()
