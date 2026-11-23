"""Train only on train, select only on validation. Evaluation is a separate command."""
import argparse
import csv
import gzip
import hashlib
import json
import time
from pathlib import Path
import numpy as np
from q_policy_v2 import (N_STATES, RISK_EDGES, LOAD_EDGES, SWITCH_COST,
                         prior_table, extract_policy, run_episode)
from q_policy_v3 import train_pass


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def evaluate(episodes, config, policy, reference_rate, record=False):
    results = []
    for e in episodes:
        metrics, trace = run_episode(e, config, policy, reference_rate, record=record)
        results.append({k: e[k] for k in ('episode', 'protocol', 'split', 'difficulty')} |
                       metrics | ({'trace': trace} if record else {}))
    return results


def pool(results):
    attempts = sum(r['probe_attempts'] for r in results)
    attacks = sum(r['attack_units'] for r in results)
    return {'normal_success': sum(r['probe_successes'] for r in results) / max(1, attempts),
            'normal_limited': sum(r['normal_limited'] for r in results) / max(1, attempts),
            'normal_capacity_failed': sum(r['normal_capacity_failed'] for r in results) / max(1, attempts),
            'attack_limited': 1 - sum(r['attack_admitted_units'] for r in results) / max(1, attacks),
            'normal_attempts': attempts,
            'switch_rate': sum(r['changes'] for r in results) / max(1, sum(r['decisions'] for r in results)),
            'queue_pressure': float(np.mean([r['mean_queue_pressure'] for r in results]))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--passes', type=int, default=60)
    parser.add_argument('--seed', type=int, default=314159)
    args = parser.parse_args()
    if args.passes < 1:
        parser.error('Positive pass count required')
    args.output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    source_spec = json.loads((args.source / 'run-spec.json').read_text())
    cache = args.source / 'replay-inputs.json.gz'
    assert digest(cache) == source_spec['cache_sha256']
    with gzip.open(cache, 'rt') as stream:
        cached = json.load(stream)
    # Test events are discarded before any training, selection or calibration.
    data = [e for e in cached['episodes'] if e['split'] in ('train', 'validation')]
    spec = {'version': 'q-v3-paired-difference', 'seed': args.seed, 'passes': args.passes,
            'source_cache_sha256': digest(cache), 'calibration': cached['calibration'],
            'states': 48, 'actions': 3, 'state': ['risk', 'queue pressure', 'previous quota'],
            'risk_edges': RISK_EDGES, 'queue_edges': LOAD_EDGES,
            'evaluation_reward': '(normal successes - normal failures - 0.02 * switches) / normal_train_reference_rate',
            'training_reward': 'evaluation_reward(action) - evaluation_reward(keep_previous); paired same-source counterfactual',
            'difference_reward_caveat': 'credit shaping; no claim of policy equivalence to the global discounted objective',
            'gamma': .9, 'alpha': 'min(0.2, 1/sqrt(cell_visits))',
            'training': 'one random active source; all allowed actions tried on identical cloned state; '
                        'other sources keep frozen pass policy; one branch advances behavior trajectory',
            'policy_constraints': 'action index nondecreasing in risk and queue pressure, separately '
                                  'for each previous quota; max one-level change per second',
            'policy_extraction': 'exact dynamic program maximizing sum of raw Q values; raw values preserved',
            'cutoff': 'time-limit bootstrap at end of 16s capture; not a true terminal service state',
            'selection': 'validation pooled normal success first, lower switch rate breaks ties; checkpoint every 5 passes plus initial prior',
            'simulation_only': True, 'code_sha256': {n: digest(Path(__file__).with_name(n)) for n in
                                                  ('q_policy_v2.py', 'q_policy_v3.py', 'train_q_v3.py', 'q_replay.py')}}
    (args.output / 'run-spec.json').write_text(json.dumps(spec, indent=2))
    summaries = {}
    for p_index, protocol in enumerate(('http', 'syn', 'udp')):
        train = [e for e in data if e['protocol'] == protocol and e['split'] == 'train']
        validation = [e for e in data if e['protocol'] == protocol and e['split'] == 'validation']
        assert not {e['episode'] for e in train} & {e['episode'] for e in validation}
        reference = sum(sum(5 <= t < e['duration'] and probe for t, ip, units, probe, attack in e['events'])
                        for e in train) / sum(e['duration'] - 5 for e in train)
        assert reference > 0
        config = cached['calibration'][protocol]
        q = np.zeros((N_STATES, 3))
        visits = np.zeros_like(q, dtype=int)
        policy = prior_table()
        initial = pool(evaluate(validation, config, policy, reference))
        best_key = (initial['normal_success'], -initial['switch_rate'])
        best_q, best_policy, best_visits, best_pass = q.copy(), policy.copy(), visits.copy(), 0
        best_metrics = initial
        history = [{'pass': 0, 'validation': initial}]
        rng = np.random.default_rng(args.seed + p_index)
        for iteration in range(1, args.passes + 1):
            epsilon = 1 - .95 * (iteration - 1) / max(1, args.passes - 1)
            reward = train_pass(train, config, q, policy, visits, reference, rng, epsilon)
            policy = extract_policy(q)
            row = {'pass': iteration, 'training_mean_reward': reward, 'epsilon': epsilon,
                   'visited_states': int((visits.sum(axis=1) > 0).sum())}
            if iteration % 5 == 0 or iteration == args.passes:
                metrics = pool(evaluate(validation, config, policy, reference))
                row['validation'] = metrics
                key = (metrics['normal_success'], -metrics['switch_rate'])
                if key > best_key:
                    best_key, best_pass, best_metrics = key, iteration, metrics
                    best_q, best_policy, best_visits = q.copy(), policy.copy(), visits.copy()
                print(f'{protocol} {iteration}/{args.passes}: validation success={metrics["normal_success"]:.4f}, '
                      f'best={best_key[0]:.4f} at {best_pass}, states={row["visited_states"]}', flush=True)
            history.append(row)
        folder = args.output / protocol
        folder.mkdir()
        for name, value in [('qtable', best_q), ('policy', best_policy), ('visits', best_visits),
                            ('qtable-final', q), ('policy-final', policy)]:
            np.save(folder / (name + '.npy'), value)
        (folder / 'training-history.json').write_text(json.dumps(history, indent=2))
        with (folder / 'qtable.csv').open('w', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(['risk_bin', 'queue_bin', 'previous_action', 'q_loose', 'q_medium', 'q_strict',
                             'deployed_action', 'deployed_limit', 'visits_loose', 'visits_medium', 'visits_strict'])
            for state in range(48):
                writer.writerow([state // 12, state // 3 % 4, state % 3] + best_q[state].tolist() +
                                [int(best_policy[state]), config['limits'][best_policy[state]]] + best_visits[state].tolist())
        summaries[protocol] = {'selected_pass': best_pass, 'reference_rate': reference,
                               'prior_validation': initial, 'selected_validation': best_metrics,
                               'visited_states': int((best_visits.sum(axis=1) > 0).sum()),
                               'source_train_episodes': len(train), 'source_validation_episodes': len(validation)}
    (args.output / 'summary-validation.json').write_text(json.dumps(summaries, indent=2))
    (args.output / 'completion.json').write_text(json.dumps({'wall_seconds': time.monotonic() - started,
                                                           'test_evaluated': False}, indent=2))
    print(json.dumps(summaries, indent=2), flush=True)


if __name__ == '__main__':
    main()
