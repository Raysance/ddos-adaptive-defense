"""Extract source/window features from actual ingress observations, then attach offline labels."""
import argparse
from collections import defaultdict
import csv
import gzip
import json
import math
from pathlib import Path
import subprocess
from mlp_common import SERVER, HTTP_PORT, UDP_PORT, FEATURES, FEATURE_VERSION

WINDOW = 5.0
BIN = .1


def burst(times, left, window=WINDOW):
    """Legacy peak/mean ratio, retained for comparisons with frozen v1 weights."""
    if not times:
        return 0.0
    bins = [0] * round(window / BIN)
    for t in times:
        index = min(len(bins) - 1, max(0, int((t - left) / BIN)))
        bins[index] += 1
    return max(bins) * len(bins) / len(times)


def burst_excess(times, left, window=WINDOW):
    """Excess sample dispersion over conditional uniform Poisson arrival counts.

    A single event contains no evidence of clustering and scores zero; n events
    in one bin score n-1. This describes timing, not whether traffic is malicious.
    """
    if len(times) < 2:
        return 0.0
    bins = [0] * round(window / BIN)
    if len(bins) < 2:
        raise ValueError('Window must span at least two bins')
    for t in times:
        index = min(len(bins) - 1, max(0, int((t - left) / BIN)))
        bins[index] += 1
    mean = len(times) / len(bins)
    variance = sum((n - mean)**2 for n in bins) / (len(bins) - 1)
    return max(0.0, variance / mean - 1)


def packets(path):
    fields = ['frame.time_epoch', 'ip.src', 'ip.dst', 'tcp.srcport', 'tcp.dstport',
              'tcp.flags.syn', 'tcp.flags.ack', 'tcp.seq_raw', 'tcp.ack_raw',
              'udp.srcport', 'udp.dstport', 'ip.len']
    args = ['tshark', '-n', '-r', '-', '-T', 'fields', '-E', 'occurrence=f']
    for f in fields:
        args.extend(['-e', f])
    opener = gzip.open if str(path).endswith('.gz') else open
    with opener(path, 'rb') as stream:
        # tshark reads via stdin, preserving the VM's filesystem sandbox policy.
        proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        import threading
        def feed():
            import shutil
            try:
                shutil.copyfileobj(stream, proc.stdin)
            finally:
                proc.stdin.close()
        thread = threading.Thread(target=feed)
        thread.start()
        for line in proc.stdout:
            values = line.decode().rstrip('\n').split('\t')
            if len(values) == len(fields) and values[0]:
                yield dict(zip(fields, values))
        thread.join()
        err = proc.stderr.read().decode()
        if proc.wait():
            raise RuntimeError(err)


def extract_episode(folder):
    plan = json.loads((folder / 'plan.json').read_text())
    start, duration = plan['start'], plan['duration']
    attacks = {p: {a['ip'] for a in plan['actors'] if a['role'] == 'attack' and a['protocol'] == p}
               for p in FEATURES}
    raw_syn_keys = set()
    raw_syn_times = defaultdict(list)
    sent_log = folder / 'attack-sent.jsonl'
    if sent_log.exists():
        for line in sent_log.read_text().splitlines():
            r = json.loads(line)
            if r['protocol'] == 'syn' and 'sent_bytes' in r:
                raw_syn_times[r['ip']].append(r['time'] - start)
                if r.get('raw_syn_port') is not None:
                    raw_syn_keys.add((r['ip'], r['raw_syn_port'], r['raw_syn_seq']))
    http = defaultdict(list)
    log = folder / 'http-ingress.jsonl'
    if log.exists():
        for line in log.read_text().splitlines():
            r = json.loads(line)
            http[r['ip']].append((r['time'] - start, r['connection']))
    udp = defaultdict(list)
    syn = defaultdict(list)
    handshakes = {}
    latest = {}
    packet_count = 0
    source = folder / 'traffic.pcap'
    if not source.exists():
        source = folder / 'traffic.pcap.gz'
    for packet in packets(source):
        packet_count += 1
        t = float(packet['frame.time_epoch']) - start
        src, dst = packet['ip.src'], packet['ip.dst']
        if packet['udp.dstport'] == str(UDP_PORT) and dst == SERVER:
            udp[src].append((t, int(packet['ip.len'])))
        if not packet['tcp.srcport']:
            continue
        sport, dport = int(packet['tcp.srcport']), int(packet['tcp.dstport'])
        s, a = (packet['tcp.flags.syn'].lower() in ('1', 'true'),
                packet['tcp.flags.ack'].lower() in ('1', 'true'))
        seq, ack = int(packet['tcp.seq_raw']), int(packet['tcp.ack_raw'])
        if dst == SERVER and dport == HTTP_PORT and s and not a:
            key = (src, sport, seq)
            repeated = key in handshakes
            syn[src].append((t, repeated, key in raw_syn_keys))
            if not repeated:
                handshakes[key] = {'time': t, 'synack': None, 'complete': None, 'server_seq': None}
            latest[(src, sport)] = key
        elif src == SERVER and sport == HTTP_PORT and s and a:
            key = (dst, dport, (ack - 1) & 0xffffffff)
            if key in handshakes:
                h = handshakes[key]
                if h['synack'] is None:
                    h['synack'], h['server_seq'] = t, seq
        elif dst == SERVER and dport == HTTP_PORT and a and not s:
            key = latest.get((src, sport))
            if key in handshakes:
                h = handshakes[key]
                if h['server_seq'] is not None and ack == (h['server_seq'] + 1) & 0xffffffff and h['complete'] is None:
                    h['complete'] = t
    by_ip = defaultdict(list)
    for (ip, port, seq), h in handshakes.items():
        by_ip[ip].append(h)
    with (folder / 'timeline.csv').open('w', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=['protocol', 'label', 'time', 'event_rate', 'byte_rate', 'active_sources'], lineterminator='\n')
        writer.writeheader()
        for protocol in plan['protocols']:
            data = {'http': http, 'syn': syn, 'udp': udp}[protocol]
            buckets = defaultdict(list)
            for ip, obs in data.items():
                for observation in obs:
                    t, value = observation[:2]
                    if 0 <= t < duration:
                        buckets[(int(ip in attacks[protocol]), int(t / .25))].append((ip, value))
            for label in (0, 1):
                for index in range(duration * 4):
                    values = buckets[(label, index)]
                    writer.writerow({'protocol': protocol, 'label': label, 'time': index * .25,
                                     'event_rate': len(values) / .25,
                                     'byte_rate': sum(v[1] for v in values) / .25 if protocol == 'udp' else 0,
                                     'active_sources': len({v[0] for v in values})})
    rows = []
    for end in range(int(WINDOW), duration + 1):
        left = end - WINDOW
        for protocol in plan['protocols']:
            source_data = {'http': http, 'syn': syn, 'udp': udp}[protocol]
            for ip, observations in source_data.items():
                values = [v for v in observations if left <= v[0] < end]
                if not values:
                    continue
                row = {'episode': plan['episode'], 'split': plan['split'], 'protocol': protocol,
                       'difficulty': plan['difficulty'], 'ip': ip, 'window_end': end,
                       'traffic_pattern': plan.get('pattern', 'legacy_pulse'),
                       'label': int(ip in attacks[protocol]), 'events': len(values),
                       'eligible_handshakes': '', 'handshake_missing': False}
                tail = [v for v in values if end - 1 <= v[0] < end]
                row['tail_total_units'] = sum(v[1] for v in tail) if protocol == 'udp' else len(tail)
                row['tail_attack_units'] = row['tail_total_units'] if row['label'] else 0
                if protocol == 'http':
                    row.update(request_rate=len(values) / WINDOW,
                               burst_ratio=burst([v[0] for v in values], left),
                               burst_excess=burst_excess([v[0] for v in values], left),
                               requests_per_connection=len(values) / len({v[1] for v in values}))
                elif protocol == 'udp':
                    row.update(packet_rate=len(values) / WINDOW,
                               byte_rate=sum(v[1] for v in values) / WINDOW,
                               burst_excess=burst_excess([v[0] for v in values], left),
                               burst_ratio=burst([v[0] for v in values], left))
                else:
                    # A completed cover connection alone is not a SYN-flood-positive window.
                    row['label'] = int(any(v[2] for v in values) if raw_syn_keys else
                                       any(left <= t < end for t in raw_syn_times[ip]))
                    row['tail_attack_units'] = sum(v[2] for v in tail) if raw_syn_keys else sum(
                        end - 1 <= t < end for t in raw_syn_times[ip])
                    # Only SYNs answered by the server and old enough to observe an ACK.
                    # No future completion after this window end is used.
                    eligible = [h for h in by_ip[ip] if left <= h['time'] < end
                                and h['synack'] is not None and h['synack'] <= end - 1]
                    completed = sum(h['complete'] is not None and h['complete'] <= h['synack'] + 1
                                    for h in eligible)
                    row.update(syn_rate=len(values) / WINDOW,
                               handshake_completion=completed / len(eligible) if eligible else float('nan'),
                               syn_retransmission_ratio=sum(v[1] for v in values) / len(values),
                               eligible_handshakes=len(eligible), handshake_missing=not eligible)
                rows.append(row)
    return rows, {'episode': plan['episode'], 'captured_packets': packet_count,
                  'http_requests': sum(map(len, http.values())),
                  'syn_packets': sum(map(len, syn.values())),
                  'udp_packets': sum(map(len, udp.values())),
                  'rows': len(rows)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('dataset')
    a = p.parse_args()
    root = Path(a.dataset)
    rows, quality = [], []
    for folder in sorted((root / 'episodes').iterdir()):
        if not (folder / 'complete.json').exists():
            raise RuntimeError(f'Incomplete episode: {folder}')
        values, stats = extract_episode(folder)
        rows.extend(values)
        quality.append(stats)
    columns = ['episode', 'split', 'protocol', 'difficulty', 'traffic_pattern', 'ip', 'window_end', 'label',
               'events', 'eligible_handshakes', 'handshake_missing', 'tail_total_units', 'tail_attack_units', 'burst_ratio'] + list(dict.fromkeys(f for fs in FEATURES.values() for f in fs))
    with (root / 'features.csv').open('w', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=columns, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    (root / 'capture-quality.json').write_text(json.dumps(quality, indent=2))
    summary = {p: {s: {str(y): sum(r['protocol'] == p and r['split'] == s and r['label'] == y for r in rows)
                           for y in (0, 1)} for s in ('train', 'validation', 'test')} for p in FEATURES}
    (root / 'sample-counts.json').write_text(json.dumps(summary, indent=2))
    (root / 'feature-schema.json').write_text(json.dumps({
        'version': FEATURE_VERSION, 'features': FEATURES, 'window_seconds': WINDOW,
        'stride_seconds': 1, 'bin_seconds': BIN,
        'burst_excess': 'max(0, sample_variance(bin_counts) / mean(bin_counts) - 1); N<2 => 0',
        'burst_ratio': 'Legacy diagnostic only; not a v2 model input',
        'note': 'Timing dispersion is not a maliciousness label. v1 weights require v1 feature names.'}, indent=2))
    print(json.dumps({'rows': len(rows), 'counts': summary}, indent=2), flush=True)


if __name__ == '__main__':
    main()
