"""Build a replay cache from frozen observations; never generate traffic or fit an MLP."""
import csv
import gzip
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path

import joblib
import numpy as np

from extract_mlp_features import packets
from mlp_common import FEATURES, SERVER, HTTP_PORT, UDP_PORT
from mlp.naive_rules import calibrate_normal_p95


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def p95(values):
    values = sorted(values)
    return values[math.ceil(.95 * len(values)) - 1]


def build_cache(dataset, models, output):
    dataset, models, output = map(Path, (dataset, models, output))
    if output.exists():
        raise FileExistsError(output)
    rows = list(csv.DictReader((dataset / 'features.csv').open()))
    manifest = json.loads((dataset / 'manifest.json').read_text())
    dataset_hash = digest(dataset / 'features.csv')
    scores = defaultdict(lambda: defaultdict(dict))
    hashes = {'features.csv': dataset_hash}
    for protocol, fields in FEATURES.items():
        folder = models / f'{protocol}-train-mixed_full'
        config = json.loads((folder / 'config.json').read_text())
        assert config['dataset_sha256'] == dataset_hash and config['features'] == fields
        model = joblib.load(folder / 'model.joblib')
        hashes[f'{protocol}/model.joblib'] = digest(folder / 'model.joblib')
        selected = [r for r in rows if r['protocol'] == protocol]
        x = np.array([[float(r[f]) if r[f] else np.nan for f in fields] for r in selected])
        probability = model.predict_proba(x)[:, 1]
        for row, score in zip(selected, probability):
            scores[(row['episode'], protocol)][str(int(row['window_end']))][row['ip']] = float(score)
    episodes = []
    normal_totals = defaultdict(list)
    for number, plan in enumerate(sorted(manifest['episodes'], key=lambda p: p['episode'])):
        folder = dataset / 'episodes' / plan['episode']
        plan = json.loads((folder / 'plan.json').read_text())
        start, duration = plan['start'], plan['duration']
        normal_ips = {p: {a['ip'] for a in plan['actors']
                          if a['role'] == 'normal' and a['protocol'] == p} for p in FEATURES}
        # HTTP clients also complete TCP handshakes. Their SYNs are legitimate probes.
        normal_ips['syn'] |= normal_ips['http']
        attack_ips = {p: {a['ip'] for a in plan['actors']
                          if a['role'] == 'attack' and a['protocol'] == p} for p in FEATURES}
        raw_syn_keys = set()
        for line in (folder / 'attack-sent.jsonl').read_text().splitlines():
            event = json.loads(line)
            if event.get('raw_syn_port') is not None:
                raw_syn_keys.add((event['ip'], event['raw_syn_port'], event['raw_syn_seq']))
        traces = defaultdict(list)

        def add(protocol, when, ip, units, attack):
            if protocol in plan['protocols'] and 0 <= when < duration:
                # Probe membership is experiment instrumentation, not a policy input.
                traces[protocol].append([when, ip, units, ip in normal_ips[protocol], attack])

        for line in (folder / 'http-ingress.jsonl').read_text().splitlines():
            event = json.loads(line)
            add('http', event['time'] - start, event['ip'], 1, event['ip'] in attack_ips['http'])
        source = folder / 'traffic.pcap'
        if not source.exists():
            source = folder / 'traffic.pcap.gz'
        hashes[f"{plan['episode']}/capture"] = digest(source)
        hashes[f"{plan['episode']}/http-ingress.jsonl"] = digest(folder / 'http-ingress.jsonl')
        hashes[f"{plan['episode']}/plan.json"] = digest(folder / 'plan.json')
        hashes[f"{plan['episode']}/attack-sent.jsonl"] = digest(folder / 'attack-sent.jsonl')
        for packet in packets(source):
            if packet['ip.dst'] != SERVER:
                continue
            when, ip = float(packet['frame.time_epoch']) - start, packet['ip.src']
            if packet['udp.dstport'] == str(UDP_PORT):
                add('udp', when, ip, int(packet['ip.len']), ip in attack_ips['udp'])
            elif (packet['tcp.dstport'] == str(HTTP_PORT)
                  and packet['tcp.flags.syn'].lower() in ('1', 'true')
                  and packet['tcp.flags.ack'].lower() not in ('1', 'true')):
                key = (ip, int(packet['tcp.srcport']), int(packet['tcp.seq_raw']))
                add('syn', when, ip, 1, key in raw_syn_keys)
        for protocol in plan['protocols']:
            events = sorted(traces[protocol], key=lambda e: e[0])
            # Independent check against archived, nonoverlapping one-second tails.
            totals = defaultdict(float)
            for when, ip, units, _, _ in events:
                totals[(int(when) + 1, ip)] += units
            for row in rows:
                if row['episode'] == plan['episode'] and row['protocol'] == protocol:
                    assert totals[(int(row['window_end']), row['ip'])] == float(row['tail_total_units'])
            if plan['split'] == 'train':
                by_second = defaultdict(float)
                for when, ip, units, probe, _ in events:
                    if probe:
                        by_second[int(when)] += units
                normal_totals[protocol].extend(by_second[t] for t in range(duration))
            episodes.append({k: plan[k] for k in ('episode', 'split', 'difficulty', 'duration')} | {
                'protocol': protocol, 'events': events,
                'scores': scores[(plan['episode'], protocol)]})
        if (number + 1) % 10 == 0:
            print(f'Cached {number + 1}/{len(manifest["episodes"])} recorded episodes', flush=True)
    calibration = {}
    for protocol in FEATURES:
        base = calibrate_normal_p95(rows, protocol)['threshold']
        normal_capacity = p95(normal_totals[protocol])
        calibration[protocol] = {'per_ip_p95': base, 'limits': [2 * base, base, .5 * base],
                                 'normal_total_p95': normal_capacity,
                                 'capacity': 1.25 * normal_capacity,
                                 'unit': 'IP bytes/s' if protocol == 'udp' else 'events/s'}
    payload = {'version': 'q-replay-v1', 'source_hashes': hashes, 'calibration': calibration,
               'episodes': episodes, 'generator_version': manifest['generator_version']}
    output.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(output, 'wt') as stream:
        json.dump(payload, stream, separators=(',', ':'))
    return payload
