"""Evaluate frozen Q policies and fixed comparators; never fit or select on test."""
import argparse
import gzip
import json
import re
from pathlib import Path
import numpy as np
from qlearning.q_replay import episode_run
from qlearning.global_quota import global_episode
from qlearning.q_policy_v4 import assert_policy, extract_policy, prior_table, run_episode
from qlearning.train_q_v4 import digest, pool


def load_cache(path):
    with gzip.open(path, 'rt') as stream:
        return json.load(stream)


def policy_files(folder, protocol):
    spec = json.loads((folder / 'selection.json').read_text())
    q = np.load(folder / protocol / 'qtable.npy', allow_pickle=False)
    policy = np.load(folder / protocol / 'policy.npy', allow_pickle=False)
    visits = np.load(folder / protocol / 'visits.npy', allow_pickle=False)
    assert digest(folder / protocol / 'qtable.npy') == spec['protocols'][protocol]['qtable_sha256']
    assert digest(folder / protocol / 'policy.npy') == spec['protocols'][protocol]['policy_sha256']
    assert_policy(policy)
    assert np.array_equal(policy, extract_policy(q))
    return spec, q, policy, visits


def paired_difference(rows, protocol, comparator):
    """Paired scenario/repetition blocks, never treat overlapping windows as IID."""
    subset = [r for r in rows if r['protocol'] == protocol and r['policy'] in ('q_new', comparator)]
    blocks = sorted({re.sub(r'-d[123]-', '-d*-', r['episode']) for r in subset})
    differences = []
    for block in blocks:
        selected = [r for r in subset if re.sub(r'-d[123]-', '-d*-', r['episode']) == block]
        new = pool([r for r in selected if r['policy'] == 'q_new'])
        baseline = pool([r for r in selected if r['policy'] == comparator])
        differences.append({'block': block, 'normal_attempts': new['normal_attempts'],
                            'difference_pp': 100 * (new['normal_success'] - baseline['normal_success'])})
    return {'blocks': differences, 'independent_blocks': len(blocks),
            'note': 'Three difficulties share a normal plan inside each block; few blocks, no significance claim.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--original', type=Path, required=True)
    p.add_argument('--final', type=Path, required=True)
    p.add_argument('--sensitivity', type=Path, action='append', default=[])
    p.add_argument('--label', choices=('reused_test', 'new_seed_test'), required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    data = load_cache(a.cache)
    selected = json.loads((a.final / 'selection.json').read_text())
    assert data['calibration'] == selected['calibration']
    if a.label == 'new_seed_test':
        assert data['frozen_selection_sha256'] == digest(a.final / 'selection.json')
        assert all(e['split'] == 'test' for e in data['episodes'])
    else:
        assert digest(a.cache) == selected['source_cache_sha256']
    summaries, detailed, audits = {}, [], {}
    for protocol in ('http', 'syn', 'udp'):
        config = data['calibration'][protocol]
        episodes = [e for e in data['episodes'] if e['protocol'] == protocol and e['split'] == 'test']
        spec, q, policy, visits = policy_files(a.final, protocol)
        reference = spec['protocols'][protocol]['reference_rate']
        old_q = np.load(a.original / protocol / 'qtable.npy', allow_pickle=False)
        controllers = {'global_quota': lambda e: global_episode(e, config, record=True),
                       'mlp_static': lambda e: episode_run(e, config, 'mlp_static', record=True),
                       'q_old': lambda e: episode_run(e, config, 'q', old_q, record=True),
                       'untrained_prior': lambda e: run_episode(e, config, prior_table(), reference, record=True),
                       'q_new': lambda e: run_episode(e, config, policy, reference, record=True)}
        for folder in a.sensitivity:
            ss, sq, sp, sv = policy_files(folder, protocol)
            assert ss['protocols'][protocol]['selected_pass'] == spec['protocols'][protocol]['selected_pass']
            assert ss['calibration'] == data['calibration']
            controllers[f'q_seed_{ss["seed"]}'] = lambda e, sp=sp: run_episode(e, config, sp, reference, record=True)
        rows = []
        for episode in episodes:
            counts = set()
            for name, controller in controllers.items():
                metrics, trace = controller(episode)
                assert metrics['probe_attempts'] == metrics['probe_successes'] + metrics['normal_limited'] + metrics['normal_capacity_failed']
                counts.add(metrics['probe_attempts'])
                rows.append({k: episode[k] for k in ('episode', 'protocol', 'split', 'difficulty')} |
                            {'policy': name, **metrics, 'trace': trace})
            assert len(counts) == 1
        summaries[protocol] = {name: pool([r for r in rows if r['policy'] == name]) for name in controllers}
        main_rows = [r for r in rows if r['policy'] == 'q_new']
        choices = [v for r in main_rows for t in r['trace'] for v in t['choices'].values()]
        unseen = sum(visits[v['state']].sum() == 0 for v in choices)
        raw = np.array([max([a for a in range(3) if abs(a - (s % 3)) <= 1], key=lambda a: q[s, a]) for s in range(48)])
        audits[protocol] = {'episodes': len(episodes), 'visited_training_states': int((visits.sum(axis=1) > 0).sum()),
                            'test_decisions': len(choices), 'decisions_in_unvisited_state': int(unseen),
                            'policy_differs_from_raw_argmax_rows': int((raw != policy).sum()),
                            'risk_load_previous_monotonicity_violations': 0,
                            'prior_is_imposed': True, 'state_rows': 48}
        detailed.extend(rows)
    # Reproduce old results exactly, guarding against quietly changing the server or comparator.
    if a.label == 'reused_test':
        expected = load_cache(a.original / 'test-results.json.gz')
        for r in detailed:
            if r['policy'] in ('q_old', 'mlp_static'):
                old_name = 'q' if r['policy'] == 'q_old' else 'mlp_static'
                old = next(x for x in expected if x['episode'] == r['episode'] and x['protocol'] == r['protocol'] and x['policy'] == old_name)
                assert {k: v for k, v in r.items() if k != 'policy'} == {k: v for k, v in old.items() if k != 'policy'}
    result = {'label': a.label, 'simulation_only': True, 'summary': summaries, 'policy_audit': audits,
              'cache_sha256': digest(a.cache), 'frozen_selection_sha256': digest(a.final / 'selection.json'),
              'paired_differences': {p: {c: paired_difference(detailed, p, c) for c in
                                     ('global_quota', 'mlp_static', 'q_old', 'untrained_prior')}
                                     for p in summaries},
              'code_sha256': digest(Path(__file__)), 'training_or_selection': False}
    (a.output / 'summary.json').write_text(json.dumps(result, indent=2))
    with gzip.open(a.output / 'episode-results.json.gz', 'wt') as stream:
        json.dump(detailed, stream, separators=(',', ':'))
    print(json.dumps(summaries, indent=2), flush=True)


if __name__ == '__main__':
    main()
