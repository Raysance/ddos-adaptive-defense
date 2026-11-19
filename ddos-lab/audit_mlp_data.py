"""Summarize capture integrity, measured traffic budgets, client outcomes and sender overhead."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np


def main():
    p = argparse.ArgumentParser()
    p.add_argument('dataset')
    a = p.parse_args()
    root = Path(a.dataset)
    manifest = json.loads((root / 'manifest.json').read_text())
    episodes = []
    for folder in sorted((root / 'episodes').iterdir()):
        plan = json.loads((folder / 'plan.json').read_text())
        complete = json.loads((folder / 'complete.json').read_text())
        timeline = list(csv.DictReader((folder / 'timeline.csv').open()))
        normal = [json.loads(line) for name in ('normal-access.jsonl', 'normal-dns.jsonl')
                  for line in (folder / name).read_text().splitlines()]
        attack = [json.loads(line) for line in (folder / 'attack-sent.jsonl').read_text().splitlines()]
        latencies = defaultdict(list)
        statuses = Counter()
        for event in normal:
            statuses[(event['protocol'], event['success'])] += 1
            if event.get('latency') is not None:
                latencies[event['protocol']].append(event['latency'])
        probe = {}
        for protocol in plan['protocols']:
            total = sum(statuses[(protocol, ok)] for ok in (False, True))
            probe[protocol] = {'attempts': total, 'successes': statuses[(protocol, True)],
                               'success_rate': statuses[(protocol, True)] / total if total else None,
                               'p95_latency_seconds': float(np.quantile(latencies[protocol], .95)) if latencies[protocol] else None}
        budgets = {}
        for protocol in plan['protocols']:
            actors = [a for a in plan['actors'] if a['role'] == 'attack' and a['protocol'] == protocol]
            observed = [r for r in timeline if r['protocol'] == protocol and r['label'] == '1']
            key = 'byte_rate' if protocol == 'udp' else 'event_rate'
            actual = float(np.mean([float(r[key]) for r in observed]))
            target = actors[0]['episode_target_mean']
            budgets[protocol] = {'expected_mean': target, 'observed_mean': actual,
                                  'relative_difference': (actual - target) / target,
                                  'unit': actors[0]['budget_unit']}
        resources = defaultdict(list)
        if (folder / 'resources.jsonl').exists():
            for line in (folder / 'resources.jsonl').read_text().splitlines():
                sample = json.loads(line)
                if plan['start'] <= sample['time'] <= plan['start'] + plan['duration']:
                    for role, values in sample['components'].items():
                        resources[role].append(values)
        resource_summary = {role: {'mean_cpu_percent_one_core': float(np.mean([v['cpu_percent_one_core'] for v in values])),
                                   'peak_rss_mib': max(v['rss_bytes'] for v in values) / 1024**2}
                            for role, values in resources.items()}
        lag = [max(0, r['schedule_lag']) for r in attack if 'schedule_lag' in r]
        errors = Counter(r.get('error') for r in attack if r.get('error'))
        episodes.append({'episode': plan['episode'], 'split': plan['split'], 'difficulty': plan['difficulty'],
                         'capture_drops': complete['capture_drops'], 'budgets': budgets, 'normal_clients': probe,
                         'attack_schedule_lag_p99_seconds': float(np.quantile(lag, .99)) if lag else None,
                         'attack_generator_errors': dict(errors), 'process_resources': resource_summary,
                         'wall_seconds': complete['wall_seconds']})
    features = list(csv.DictReader((root / 'features.csv').open()))
    syn = [r for r in features if r['protocol'] == 'syn']
    summary = {'episodes': len(episodes), 'window_samples': len(features),
               'split_episodes': dict(Counter(e['split'] for e in episodes)),
               'capture_drops': sum(e['capture_drops'] for e in episodes),
               'syn_missing_handshake_rows': sum(r['handshake_missing'] == 'True' for r in syn),
               'syn_rows': len(syn), 'source_hashes': manifest['source_sha256'],
               'total_episode_wall_seconds': sum(e['wall_seconds'] for e in episodes),
               'max_attack_schedule_lag_p99_seconds': max(e['attack_schedule_lag_p99_seconds'] or 0 for e in episodes),
               'generator_queue_full_errors': sum(e['attack_generator_errors'].get('generator_queue_full', 0) for e in episodes),
               'note': 'Process CPU excludes uncharged kernel and other namespace service overhead; 100% = one core.'}
    (root / 'audit.json').write_text(json.dumps({'summary': summary, 'episodes': episodes}, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
