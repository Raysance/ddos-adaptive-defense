"""Audit archived models against the frozen data, including a metadata-leakage check."""
import argparse
import csv
import json
from pathlib import Path

import joblib
import numpy as np
import torch

from mlp_common import FEATURES
from tabm_trial.tabm_model import TabMRisk
from tabm_trial.train_tabm import digest, write_json


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--models', type=Path, action='append', required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    torch.set_num_threads(2)
    audit = []
    for folder in a.models:
        spec = json.loads((folder / 'run-spec.json').read_text())
        done = json.loads((folder / 'completion.json').read_text())
        dataset = Path(spec['dataset']) / 'features.csv'
        assert digest(dataset) == spec['dataset_sha256']
        for name, sha in spec['code_sha256'].items():
            assert digest(folder / 'source' / name) == sha
        rows = list(csv.DictReader(dataset.open()))
        for entry in done['models']:
            model_folder = folder / entry['path']
            assert digest(model_folder / 'weights.pt') == entry['weights_sha256']
            model = TabMRisk(model_folder)
            cfg = model.config
            protocol = cfg['protocol']
            expected = [{k: r[k] for k in ('episode', 'ip', 'window_end')} for r in rows
                        if r['split'] == 'train' and r['protocol'] == protocol]
            assert json.loads((model_folder / 'training-row-ids.json').read_text()) == expected
            old = joblib.load(Path(spec['baseline']) / f'{protocol}-train-mixed_full' / 'model.joblib')
            for step, attr in [('impute', 'statistics_'), ('scale', 'mean_'), ('scale', 'scale_')]:
                np.testing.assert_allclose(getattr(model.preprocessing.named_steps[step], attr),
                                           getattr(old.named_steps['preprocessing'].named_steps[step], attr), rtol=0, atol=1e-12)
            history = json.loads((model_folder / 'training-history.json').read_text())
            best = max(history, key=lambda r: (r['validation_balanced_accuracy'], -r['validation_log_loss']))
            assert cfg['selected_epoch'] == best['epoch']
            validation = [r for r in rows if r['protocol'] == protocol and r['split'] == 'validation'][:32]
            altered = [dict(r, ip='unseen-ip', label=str(1-int(r['label'])), difficulty='999',
                            episode='different-episode', split='different-split') for r in validation]
            np.testing.assert_array_equal(model.predict(validation), model.predict(altered))
            audit.append(dict(path=str(model_folder), features=FEATURES[protocol],
                              weights_hash_passed=True, source_hashes_passed=True,
                              training_row_ids_match=True, preprocessing_matches_frozen_mlp=True,
                              validation_checkpoint_correct=True, metadata_mutation_no_effect=True))
    write_json(a.output, dict(models_checked=len(audit), passed=True, models=audit))
    print(f'{len(audit)} models passed archive, preprocessing, split membership and metadata-leakage checks.')


if __name__ == '__main__':
    main()
