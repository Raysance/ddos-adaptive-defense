"""Frozen-MLP inference and exact event extraction for a new test-only capture."""
import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import joblib
import numpy as np
from extract_mlp_features import packets
from mlp_common import FEATURES, SERVER, HTTP_PORT, UDP_PORT


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset', type=Path)
    p.add_argument('--models', type=Path, required=True)
    p.add_argument('--source-run', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.output.exists():
        p.error('Refuse to replace existing cache')
    source_spec = json.loads((a.source_run / 'run-spec.json').read_text())
    manifest = json.loads((a.dataset / 'manifest.json').read_text())
    rows = list(csv.DictReader((a.dataset / 'features.csv').open()))
    assert all(e['split'] == 'test' for e in manifest['episodes']) and all(r['split'] == 'test' for r in rows)
    scores = defaultdict(lambda: defaultdict(dict))
    for protocol, fields in FEATURES.items():
        model_file = a.models / f'{protocol}-train-mixed_full/model.joblib'
        assert sha(model_file) == source_spec['source_hashes'][f'{protocol}/model.joblib']
        model = joblib.load(model_file)
        selected = [r for r in rows if r['protocol'] == protocol]
        x = np.array([[float(r[f]) if r[f] else np.nan for f in fields] for r in selected])
        for r, risk in zip(selected, model.predict_proba(x)[:, 1]):
            scores[(r['episode'], protocol)][str(int(r['window_end']))][r['ip']] = float(risk)
    episodes = []
    for brief in manifest['episodes']:
        folder = a.dataset / 'episodes' / brief['episode']
        plan = json.loads((folder / 'plan.json').read_text())
        normal = {p: {actor['ip'] for actor in plan['actors'] if actor['role'] == 'normal' and actor['protocol'] == p}
                  for p in FEATURES}
        normal['syn'] |= normal['http']
        attack = {p: {actor['ip'] for actor in plan['actors'] if actor['role'] == 'attack' and actor['protocol'] == p}
                  for p in FEATURES}
        raw_keys = set()
        for line in (folder / 'attack-sent.jsonl').read_text().splitlines():
            r = json.loads(line)
            if r.get('raw_syn_port') is not None:
                raw_keys.add((r['ip'], r['raw_syn_port'], r['raw_syn_seq']))
        traces = defaultdict(list)
        def add(protocol, when, ip, units, malicious):
            if protocol in plan['protocols'] and 0 <= when < plan['duration']:
                traces[protocol].append([when, ip, units, ip in normal[protocol], malicious])
        for line in (folder / 'http-ingress.jsonl').read_text().splitlines():
            r = json.loads(line)
            add('http', r['time'] - plan['start'], r['ip'], 1, r['ip'] in attack['http'])
        capture = folder / 'traffic.pcap'
        if not capture.exists():
            capture = folder / 'traffic.pcap.gz'
        for r in packets(capture):
            if r['ip.dst'] != SERVER:
                continue
            t, ip = float(r['frame.time_epoch']) - plan['start'], r['ip.src']
            if r['udp.dstport'] == str(UDP_PORT):
                add('udp', t, ip, int(r['ip.len']), ip in attack['udp'])
            elif (r['tcp.dstport'] == str(HTTP_PORT) and r['tcp.flags.syn'].lower() in ('1', 'true')
                  and r['tcp.flags.ack'].lower() not in ('1', 'true')):
                add('syn', t, ip, 1, (ip, int(r['tcp.srcport']), int(r['tcp.seq_raw'])) in raw_keys)
        for protocol in plan['protocols']:
            events = sorted(traces[protocol], key=lambda v: v[0])
            tails = defaultdict(float)
            for t, ip, units, _, _ in events:
                tails[(int(t) + 1, ip)] += units
            for r in rows:
                if r['episode'] == plan['episode'] and r['protocol'] == protocol:
                    assert tails[(int(r['window_end']), r['ip'])] == float(r['tail_total_units'])
            episodes.append({k: plan[k] for k in ('episode', 'split', 'difficulty', 'duration')} |
                            {'protocol': protocol, 'events': events, 'scores': scores[(plan['episode'], protocol)]})
    payload = {'version': 'q-fresh-holdout-20261123', 'calibration': source_spec['calibration'],
               'episodes': episodes, 'source_features_sha256': sha(a.dataset / 'features.csv'),
               'frozen_selection_sha256': manifest['frozen_selection_sha256'],
               'generator_seed': manifest['generator_seed'], 'models_retrained': False}
    with gzip.open(a.output, 'wt') as stream:
        json.dump(payload, stream, separators=(',', ':'))
    print(json.dumps({'protocol_episodes': len(episodes), 'features': len(rows),
                      'cache_sha256': sha(a.output)}, indent=2), flush=True)


if __name__ == '__main__':
    main()
