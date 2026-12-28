"""Prespecified frozen-model sustained evaluation; no fitting or selection."""
import argparse
from collections import defaultdict
import gzip
import json
import math
from pathlib import Path
import numpy as np
from evaluation.evaluate_q_duration import simulate
from evaluation.evaluate_q_final import load_cache, policy_files
from qlearning.q_policy_v2 import prior_table
from qlearning.train_q_v4 import digest, pool

POLICIES = ('global_quota', 'mlp_fixed', 'risk_prior', 'q_frozen')
PROTOCOLS = ('http', 'syn', 'udp')


def intervals(duration=180):
    return [(start, min(start + 10, duration)) for start in range(5, duration, 10)]


def aggregate(rows):
    assert rows
    value = pool(rows)
    assert np.isclose(sum(value[k] for k in ('normal_success', 'normal_limited', 'normal_capacity_failed')), 1)
    return value


def transition_boundaries(plan, protocol):
    actors = [a for a in plan['actors'] if a['role'] == 'attack' and a['protocol'] == protocol]
    segments = actors[0]['mode_segments']
    assert all(a['mode_segments'] == segments for a in actors)
    found = []
    for before, after in zip(segments, segments[1:]):
        boundary = after['start']
        anchor = math.ceil(boundary)
        if (before['end'] - before['start'] >= 5 and after['end'] - after['start'] >= 10
                and anchor - 5 >= 5 and anchor + 10 <= plan['duration']):
            found.append({'boundary': boundary, 'anchor_second': anchor,
                          'from_mode': before['mode'], 'to_mode': after['mode']})
    return found


def write_gzip(path, data):
    with gzip.open(path, 'wt') as stream:
        json.dump(data, stream, separators=(',', ':'))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--q', type=Path, required=True)
    p.add_argument('--dataset', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    cached = load_cache(a.cache)
    manifest = json.loads((a.dataset / 'manifest.json').read_text())
    assert digest(a.dataset / 'features.csv') == cached['source_features_sha256']
    assert digest(a.q / 'selection.json') == cached['frozen_selection_sha256'] == manifest['frozen_selection_sha256']
    assert len(manifest['episodes']) == 36
    plans = {e['episode']: e for e in manifest['episodes']}
    rows, steps, aligned = [], [], []
    totals, bins, minutes, difficulties, blocks = {}, {}, {}, {}, {}
    for protocol in PROTOCOLS:
        spec, _, qpolicy, _ = policy_files(a.q, protocol)
        assert spec['calibration'] == cached['calibration']
        config = cached['calibration'][protocol]
        episodes = [e for e in cached['episodes'] if e['protocol'] == protocol]
        assert len(episodes) == 18 and all(e['split'] == 'test' and e['duration'] == 180 for e in episodes)
        controllers = {'global_quota': ('global', None), 'mlp_fixed': ('fixed', None),
                       'risk_prior': ('q', prior_table()), 'q_frozen': ('q', qpolicy)}
        for episode in episodes:
            plan = plans[episode['episode']]
            metadata = {k: episode[k] for k in ('protocol', 'episode', 'difficulty')}
            metadata['normal_seed_block'] = plan['normal_seed']
            attempts = set()
            for name, (kind, policy) in controllers.items():
                total, series = simulate(episode, config, kind, policy)
                assert len(series) == 175 and [s['second'] for s in series] == list(range(5, 180))
                attempts.add(total['probe_attempts'])
                rows.append({**metadata, 'policy': name, **total})
                steps.extend({**metadata, 'policy': name, **s} for s in series)
                for boundary in transition_boundaries(plan, protocol):
                    anchor = boundary['anchor_second']
                    for label, low, high in [('before', -5, 0), ('after_0_5', 0, 5), ('after_5_10', 5, 10)]:
                        selected = [s for s in series if anchor + low <= s['second'] < anchor + high]
                        assert len(selected) == high - low
                        # A quiet individual interval can have zero probes: keep it, do not manufacture a success rate.
                        stats = pool(selected)
                        if stats['normal_attempts'] == 0:
                            for key in ('normal_success', 'normal_limited', 'normal_capacity_failed'): stats[key] = None
                        aligned.append({**metadata, 'policy': name, **boundary, 'interval': label, **stats})
            assert len(attempts) == 1
        totals[protocol] = {name: aggregate([r for r in rows if r['protocol'] == protocol and r['policy'] == name]) for name in POLICIES}
        bins[protocol] = []
        for low, high in intervals():
            bins[protocol].append({'start': low, 'end': high, 'seconds': high - low,
                                  'policies': {name: aggregate([s for s in steps if s['protocol'] == protocol and
                                      s['policy'] == name and low <= s['second'] < high]) for name in POLICIES}})
        minutes[protocol] = {}
        for label, low, high in [('minute1', 5, 60), ('minute2', 60, 120), ('minute3', 120, 180)]:
            minutes[protocol][label] = {'start': low, 'end': high, 'policies': {
                name: aggregate([s for s in steps if s['protocol'] == protocol and s['policy'] == name and
                                 low <= s['second'] < high]) for name in POLICIES}}
        difficulties[protocol] = {str(d): {name: aggregate([r for r in rows if r['protocol'] == protocol and
                       r['policy'] == name and r['difficulty'] == d]) for name in POLICIES} for d in (1, 2, 3)}
        block_ids = sorted({r['normal_seed_block'] for r in rows if r['protocol'] == protocol})
        assert len(block_ids) == 6
        blocks[protocol] = {str(block): {name: aggregate([r for r in rows if r['protocol'] == protocol and
                       r['policy'] == name and r['normal_seed_block'] == block]) for name in POLICIES} for block in block_ids}
    result = {'summary': totals, 'ten_second_bins': bins, 'minutes': minutes, 'difficulties': difficulties,
              'independent_normal_blocks': blocks, 'duration_seconds': 180, 'control_seconds': 175,
              'prespecified_example': manifest['planned_analysis']['prespecified_example'],
              'simulation_only': True, 'models_retrained': False, 'intermediate_state_reset': False,
              'frozen_policy_selection_sha256': digest(a.q / 'selection.json'),
              'calibration': cached['calibration'], 'cache_sha256': digest(a.cache), 'code_sha256': digest(__file__),
              'transition_note': 'Offline planned boundaries rounded up <1s to full decision intervals; descriptive, non-independent, not causal recovery times.'}
    (a.output / 'summary.json').write_text(json.dumps(result, indent=2))
    write_gzip(a.output / 'episode-results.json.gz', rows)
    write_gzip(a.output / 'second-results.json.gz', steps)
    write_gzip(a.output / 'transition-results.json.gz', aligned)
    print(json.dumps({'summary': totals, 'minutes': minutes}, indent=2), flush=True)


if __name__ == '__main__':
    main()
