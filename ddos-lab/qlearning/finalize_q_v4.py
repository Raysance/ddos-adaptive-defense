"""Recover best TRAINED validation checkpoints; retain prior as a separate baseline."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import numpy as np
from qlearning.q_policy_v4 import prior_table, extract_policy, train_pass, assert_policy
from qlearning.train_q_v4 import digest, evaluate, pool


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('candidate', type=Path)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--seed', type=int, help='Sensitivity run: fixed selected pass, new seed; no reselection')
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    spec = json.loads((a.candidate / 'run-spec.json').read_text())
    candidate_summary = json.loads((a.candidate / 'summary-validation.json').read_text())
    with gzip.open(a.source / 'replay-inputs.json.gz', 'rt') as stream:
        source = json.load(stream)
    assert digest(a.source / 'replay-inputs.json.gz') == spec['source_cache_sha256']
    seed = spec['seed'] if a.seed is None else a.seed
    selection = {'version': 'q-v4-final-trained', 'seed': seed, 'sensitivity': a.seed is not None,
                 'source_cache_sha256': spec['source_cache_sha256'],
                 'calibration': spec['calibration'],
                 'selection': 'best strictly-positive training pass on validation; initial prior is a separate comparator',
                 'candidate': a.candidate.name, 'protocols': {}, 'test_seen_during_selection': False}
    for index, protocol in enumerate(('http', 'syn', 'udp')):
        history = json.loads((a.candidate / protocol / 'training-history.json').read_text())
        best = max([r for r in history if r['pass'] > 0 and 'validation' in r],
                   key=lambda r: (r['validation']['normal_success'], -r['validation']['switch_rate']))
        chosen = best['pass']
        q, visits, policy = np.zeros((48, 3)), np.zeros((48, 3), dtype=int), prior_table()
        train = [e for e in source['episodes'] if e['protocol'] == protocol and e['split'] == 'train']
        validation = [e for e in source['episodes'] if e['protocol'] == protocol and e['split'] == 'validation']
        reference = candidate_summary[protocol]['reference_rate']
        if a.seed is None and chosen == candidate_summary[protocol]['selected_pass']:
            q = np.load(a.candidate / protocol / 'qtable.npy', allow_pickle=False)
            policy = np.load(a.candidate / protocol / 'policy.npy', allow_pickle=False)
            visits = np.load(a.candidate / protocol / 'visits.npy', allow_pickle=False)
        else:
            rng = np.random.default_rng(seed + index)
            for iteration in range(1, chosen + 1):
                epsilon = 1 - .95 * (iteration - 1) / max(1, spec['passes'] - 1)
                train_pass(train, spec['calibration'][protocol], q, policy, visits, reference, rng, epsilon)
                policy = extract_policy(q)
                if iteration % 10 == 0:
                    print(f'{protocol}: recovered pass {iteration}/{chosen}, seed {seed}', flush=True)
        assert_policy(policy)
        assert np.any(q != 0)
        metrics = pool(evaluate(validation, spec['calibration'][protocol], policy, reference))
        if a.seed is None:
            assert metrics == best['validation'], 'Recovery did not reproduce original checkpoint'
        folder = a.output / protocol
        folder.mkdir()
        for name, value in [('qtable', q), ('policy', policy), ('visits', visits)]:
            np.save(folder / (name + '.npy'), value)
        with (folder / 'qtable.csv').open('w', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(['risk_bin', 'queue_bin', 'previous_action', 'q_loose', 'q_medium', 'q_strict',
                             'deployed_action', 'deployed_limit', 'visits_loose', 'visits_medium', 'visits_strict'])
            for state in range(48):
                writer.writerow([state // 12, state // 3 % 4, state % 3] + q[state].tolist() +
                                [int(policy[state]), spec['calibration'][protocol]['limits'][policy[state]]] + visits[state].tolist())
        selection['protocols'][protocol] = {'selected_pass': chosen, 'validation': metrics,
                                            'prior_validation': history[0]['validation'],
                                            'reference_rate': reference,
                                            'visited_states': int((visits.sum(axis=1) > 0).sum()),
                                            'qtable_sha256': digest(folder / 'qtable.npy'),
                                            'policy_sha256': digest(folder / 'policy.npy')}
        print(protocol, chosen, metrics['normal_success'], flush=True)
    selection['code_sha256'] = {n: digest(Path(__file__).with_name(n)) for n in
                               ('q_policy_v4.py', 'q_policy_v2.py', 'finalize_q_v4.py', 'train_q_v4.py', 'q_replay.py')}
    (a.output / 'selection.json').write_text(json.dumps(selection, indent=2))


if __name__ == '__main__':
    main()
