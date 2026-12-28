"""Freeze one architecture using validation only, before running evaluate_tabm.py."""
import argparse
import json
from pathlib import Path

from tabm_trial.train_tabm import digest, write_json


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--candidate', type=Path, action='append', required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    assert not a.output.exists()
    candidates = []
    for folder in a.candidate:
        spec = json.loads((folder / 'run-spec.json').read_text())
        done = json.loads((folder / 'completion.json').read_text())
        assert spec['primary_seed'] == 2718 and not done['test_evaluated']
        candidates.append(dict(folder=str(folder), completion_sha256=digest(folder / 'completion.json'),
                               macro_validation_balanced_accuracy=done['primary_macro_validation_balanced_accuracy'],
                               baseline_macro_validation_balanced_accuracy=done['baseline_macro_validation_balanced_accuracy'],
                               dataset_sha256=spec['dataset_sha256']))
    assert len({r['dataset_sha256'] for r in candidates}) == 1
    assert len({r['baseline_macro_validation_balanced_accuracy'] for r in candidates}) == 1
    winner = max(candidates, key=lambda r: r['macro_validation_balanced_accuracy'])
    a.output.parent.mkdir(parents=True, exist_ok=True)
    selection = dict(candidates=candidates, selected=winner['folder'], primary_seed=2718,
                     criterion='macro validation balanced accuracy at 0.5 across protocols',
                     q_retrain_gate_passed=winner['macro_validation_balanced_accuracy'] > winner['baseline_macro_validation_balanced_accuracy'],
                     test_used_for_selection=False, changed_generator=False)
    write_json(a.output, selection)
    print(json.dumps(selection, indent=2))


if __name__ == '__main__':
    main()
