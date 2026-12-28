"""Verify saved tables, causal score alignment, and replay results without training."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import numpy as np
from qlearning.q_replay_data import digest
from qlearning.train_q_replay import evaluate, pooled


def matches_source(path, expected):
    """V1 manifests cover the exact source before the three imports were qualified."""
    if digest(path) == expected:
        return True
    old_imports = {
        'q_replay_data.py': ('mlp.naive_rules',),
        'train_q_replay.py': ('qlearning.q_replay_data', 'qlearning.q_replay'),
    }
    source = path.read_bytes()
    for module in old_imports.get(path.name, ()):
        qualified = f'from {module} import '.encode()
        if source.count(qualified) != 1:
            return False
        source = source.replace(qualified, f'from {module.split(".")[-1]} import '.encode())
    return hashlib.sha256(source).hexdigest() == expected


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--models', type=Path, required=True)
    parser.add_argument('--dataset', type=Path, required=True)
    args = parser.parse_args()
    folder = args.output
    spec = json.loads((folder / 'run-spec.json').read_text())
    cache = folder / 'replay-inputs.json.gz'
    assert spec['cache_sha256'] == digest(cache)
    assert spec['source_hashes']['features.csv'] == digest(args.dataset / 'features.csv')
    for name, expected in spec['code_sha256'].items():
        assert matches_source(Path(__file__).with_name(name), expected), name
    with gzip.open(cache, 'rt') as stream:
        data = json.load(stream)
    with gzip.open(folder / 'test-results.json.gz', 'rt') as stream:
        saved_results = json.load(stream)
    summary = json.loads((folder / 'summary.json').read_text())
    with (args.models / 'predictions.csv').open() as stream:
        predictions = list(csv.DictReader(stream))
    checked = {}
    for protocol in ('http', 'syn', 'udp'):
        expected = spec['source_hashes'][f'{protocol}/model.joblib']
        assert expected == digest(args.models / f'{protocol}-train-mixed_full/model.joblib')
        q = np.load(folder / protocol / 'qtable.npy', allow_pickle=False)
        visits = np.load(folder / protocol / 'visits.npy', allow_pickle=False)
        assert q.shape == visits.shape == (81, 3) and np.isfinite(q).all() and np.any(q != 0)
        history = json.loads((folder / protocol / 'training-history.json').read_text())
        candidates = [r for r in history if 'validation_reward' in r]
        best = max(candidates, key=lambda r: r['validation_reward'])
        assert best['pass'] == summary[protocol]['selected_pass']
        test = [e for e in data['episodes'] if e['protocol'] == protocol and e['split'] == 'test']
        score_lookup = {(e['episode'], int(t), ip): p for e in test
                        for t, group in e['scores'].items() for ip, p in group.items()}
        n = 0
        for row in predictions:
            if row['protocol'] == protocol and row['training_regime'] == 'mixed_full':
                key = row['episode'], int(row['window_end']), row['ip']
                assert abs(score_lookup[key] - float(row['risk'])) < 1e-12
                n += 1
        assert n == len(score_lookup)
        for policy in ('unlimited', 'loose', 'medium', 'strict', 'mlp_static', 'q'):
            results = evaluate(test, data['calibration'][protocol], policy, q,
                               record=policy in ('q', 'mlp_static'))
            original = [r for r in saved_results if r['protocol'] == protocol and r['policy'] == policy]
            assert original == results
            assert pooled(results) == summary[protocol]['policy_results'][policy]
            for r in results:
                assert r['probe_attempts'] == (r['probe_successes'] + r['normal_limited']
                                               + r['normal_capacity_failed'])
        q_results = [r for r in saved_results if r['protocol'] == protocol and r['policy'] == 'q']
        choices = [choice for r in q_results for frame in r['trace'] for choice in frame['choices'].values()]
        checked[protocol] = {'test_scores_match_archived_MLP': n, 'verified_policies': 6,
                             'verified_test_episodes_per_policy': len(test),
                             'test_decisions': len(choices),
                             'test_decisions_in_unvisited_states': sum(
                                 visits[c['state']].sum() == 0 for c in choices)}
        # Cast NumPy bool-derived counts before JSON serialization.
        checked[protocol]['test_decisions_in_unvisited_states'] = int(
            checked[protocol]['test_decisions_in_unvisited_states'])
    (folder / 'verification.json').write_text(json.dumps(checked, indent=2))
    print(json.dumps(checked, indent=2))


if __name__ == '__main__':
    main()
