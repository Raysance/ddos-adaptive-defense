"""Compare frozen 16s-trained and 32s-retrained controllers on identical 32s arrivals."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import joblib
import numpy as np
from qlearning.q_replay import Replay, RISK_EDGES, level
from qlearning.q_policy_v2 import ReplayV2, choose, prior_table
from qlearning.global_quota import GlobalQuotaReplay
from evaluation.evaluate_q_final import load_cache, policy_files
from qlearning.train_q_v4 import digest, pool
from mlp.train_mlp import metrics, matrix
from mlp_common import FEATURES


def simulate(episode, config, kind, policy=None):
    env = GlobalQuotaReplay(episode, config) if kind == 'global' else Replay(episode, config) if kind == 'fixed' else ReplayV2(episode, config)
    steps, loads = [], []
    while env.time < episode['duration']:
        before, second = env.stats.copy(), env.time
        if kind == 'global':
            actions = np.ones(len(env.ips), dtype=int)
        elif kind == 'fixed':
            states, scores, active = env.observation()
            actions = np.ones(len(env.ips), dtype=int)
            actions[active] = [level(s, RISK_EDGES) for s in scores[active]]
        else:
            states, scores, active, actions = choose(env, policy)
        _, _, _, info = env.step(actions)
        delta = {key: value - before[key] for key, value in env.stats.items()}
        if kind == 'global':
            delta['decisions'] = delta['changes'] = 0
        steps.append({'second': second, **delta, 'mean_queue_pressure': info['queue_pressure']})
        loads.append(info['queue_pressure'])
    total = env.metrics() | {'mean_queue_pressure': float(np.mean(loads))}
    if kind == 'global':
        total.update(decisions=0, changes=0, switch_rate=0.)
    for key in env.stats:
        assert np.isclose(sum(r[key] for r in steps), total[key]), key
    assert all(r['probe_attempts'] == r['probe_successes'] + r['normal_limited'] + r['normal_capacity_failed'] for r in steps)
    return total, steps


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--old-cache', type=Path, required=True)
    p.add_argument('--new-cache', type=Path, required=True)
    p.add_argument('--old-q', type=Path, required=True)
    p.add_argument('--new-q', type=Path, required=True)
    p.add_argument('--old-models', type=Path, required=True)
    p.add_argument('--new-models', type=Path, required=True)
    p.add_argument('--dataset', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    old, new = load_cache(a.old_cache), load_cache(a.new_cache)
    assert old['calibration'] == new['calibration']
    assert old['source_features_sha256'] == new['source_features_sha256'] == digest(a.dataset / 'features.csv')
    new_episodes = {(e['protocol'], e['episode']): e for e in new['episodes']}
    rows, all_steps, summary, timing, classifications, predictions = [], [], {}, {}, {}, []
    feature_rows = list(csv.DictReader((a.dataset / 'features.csv').open()))
    assert all(r['split'] == 'test' for r in feature_rows)
    models_sha = {}
    for protocol in FEATURES:
        old_spec, _, old_policy, _ = policy_files(a.old_q, protocol)
        new_spec, _, new_policy, _ = policy_files(a.new_q, protocol)
        config = old['calibration'][protocol]
        assert old_spec['calibration'] == new_spec['calibration'] == old['calibration']
        episodes = [e for e in old['episodes'] if e['protocol'] == protocol]
        assert len(episodes) == 12 and all(e['duration'] == 32 and e['split'] == 'test' for e in episodes)
        controllers = {'global_quota': ('old', 'global', None),
                       'mlp16_fixed': ('old', 'fixed', None), 'prior16': ('old', 'q', prior_table()),
                       'q16': ('old', 'q', old_policy), 'mlp32_fixed': ('new', 'fixed', None),
                       'prior32': ('new', 'q', prior_table()), 'q32': ('new', 'q', new_policy)}
        for episode in episodes:
            other = new_episodes[(protocol, episode['episode'])]
            assert episode['events'] == other['events']
            attempts = set()
            for name, (source, kind, policy) in controllers.items():
                total, steps = simulate(episode if source == 'old' else other, config, kind, policy)
                metadata = {k: episode[k] for k in ('protocol', 'episode', 'difficulty')}
                rows.append({**metadata, 'policy': name, **total})
                all_steps.extend({**metadata, 'policy': name, **r} for r in steps)
                attempts.add(total['probe_attempts'])
            assert len(attempts) == 1
        summary[protocol] = {name: pool([r for r in rows if r['protocol'] == protocol and r['policy'] == name]) for name in controllers}
        timing[protocol] = {}
        for interval, low, high in [('early_5_16', 5, 16), ('late_16_32', 16, 32)]:
            timing[protocol][interval] = {name: pool([r for r in all_steps if r['protocol'] == protocol and
                                                   r['policy'] == name and low <= r['second'] < high]) for name in controllers}
        test_rows = [r for r in feature_rows if r['protocol'] == protocol]
        x, y = matrix(test_rows, FEATURES[protocol]), np.array([int(r['label']) for r in test_rows])
        classifications[protocol] = {}
        for tag, folder in [('mlp16', a.old_models), ('mlp32', a.new_models)]:
            model_file = folder / f'{protocol}-train-mixed_full/model.joblib'
            model = joblib.load(model_file)
            probability = model.predict_proba(x)[:, 1]
            models_sha[f'{tag}/{protocol}'] = digest(model_file)
            classifications[protocol][tag] = metrics(y, probability)
            for row, risk in zip(test_rows, probability):
                cached = old if tag == 'mlp16' else new
                e = next(e for e in cached['episodes'] if e['episode'] == row['episode'] and e['protocol'] == protocol)
                assert np.isclose(e['scores'][str(int(row['window_end']))][row['ip']], risk, rtol=0, atol=1e-14)
                predictions.append({k: row[k] for k in ('episode', 'protocol', 'difficulty', 'ip', 'window_end', 'label')} |
                                   {'model': tag, 'risk': float(risk)})
    result = {'summary': summary, 'intervals': timing, 'classification': classifications,
              'simulation_only': True, 'training_performed_here': False,
              'duration_seconds': 32, 'control_seconds': 27, 'queue_reset_at_16_seconds': False,
              'model_sha256': models_sha, 'old_policy_selection_sha256': digest(a.old_q / 'selection.json'),
              'new_policy_selection_sha256': digest(a.new_q / 'selection.json'),
              'cache_sha256': {'old': digest(a.old_cache), 'new': digest(a.new_cache)}, 'code_sha256': digest(__file__)}
    (a.output / 'summary.json').write_text(json.dumps(result, indent=2))
    with gzip.open(a.output / 'episode-results.json.gz', 'wt') as f:
        json.dump(rows, f, separators=(',', ':'))
    with gzip.open(a.output / 'second-results.json.gz', 'wt') as f:
        json.dump(all_steps, f, separators=(',', ':'))
    with gzip.open(a.output / 'mlp-predictions.json.gz', 'wt') as f:
        json.dump(predictions, f, separators=(',', ':'))
    print(json.dumps({'summary': summary, 'intervals': timing}, indent=2), flush=True)


if __name__ == '__main__':
    main()
