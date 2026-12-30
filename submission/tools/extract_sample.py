"""Shared passive feature extraction for saved captures and the server interface."""
from collections import defaultdict
import gzip
import json
import math
from pathlib import Path
import subprocess
from mlp_common import SERVER, HTTP_PORT, UDP_PORT, FEATURES, FEATURE_VERSION

WINDOW = 5.0
BIN = .1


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


FIELDS = ('frame.time_epoch', 'ip.src', 'ip.dst', 'tcp.srcport', 'tcp.dstport',
          'tcp.flags.syn', 'tcp.flags.ack', 'tcp.seq_raw', 'tcp.ack_raw',
          'udp.srcport', 'udp.dstport', 'ip.len')


def decoder(args, fields=FIELDS):
    cmd = ['tshark', '-n', *args, '-T', 'fields', '-E', 'occurrence=f']
    for field in fields:
        cmd.extend(['-e', field])
    return cmd


def packets(path):
    args = decoder(['-r', '-'])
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
            if len(values) == len(FIELDS) and values[0]:
                yield dict(zip(FIELDS, values))
        thread.join()
        err = proc.stderr.read().decode()
        if proc.wait():
            raise RuntimeError(err)


def extract_episode(folder):
    meta = json.loads((folder / 'capture.json').read_text())
    log = folder / 'http-ingress.jsonl'
    requests = (json.loads(line) for line in log.read_text().splitlines()) if log.exists() else ()
    source = folder / 'traffic.pcap'
    if not source.exists():
        source = folder / 'traffic.pcap.gz'
    return observe(meta, packets(source), requests)


def observe(meta, frames, requests, http_port=HTTP_PORT, udp_port=UDP_PORT, events=None):
    # Times in features and events are relative to this interval's start.
    start, duration = meta['start'], meta['duration']
    http = defaultdict(list)
    for r in requests:
        t = r['time'] - start
        http[r['ip']].append((t, r['connection']))
        if events is not None:
            events['http'].append((t, r['ip'], 1))
    udp = defaultdict(list)
    syn = defaultdict(list)
    handshakes = {}
    latest = {}
    packet_count = 0
    for packet in frames:
        packet_count += 1
        t = float(packet['frame.time_epoch']) - start
        src, dst = packet['ip.src'], packet['ip.dst']
        if packet['udp.dstport'] == str(udp_port) and dst == SERVER:
            udp[src].append((t, int(packet['ip.len'])))
            if events is not None:
                events['udp'].append((t, src, int(packet['ip.len'])))
        if not packet['tcp.srcport']:
            continue
        sport, dport = int(packet['tcp.srcport']), int(packet['tcp.dstport'])
        s, a = (packet['tcp.flags.syn'].lower() in ('1', 'true'),
                packet['tcp.flags.ack'].lower() in ('1', 'true'))
        seq, ack = int(packet['tcp.seq_raw']), int(packet['tcp.ack_raw'])
        if dst == SERVER and dport == http_port and s and not a:
            key = (src, sport, seq)
            repeated = key in handshakes
            syn[src].append((t, repeated))
            if events is not None:
                events['syn'].append((t, src, 1))
            if not repeated:
                handshakes[key] = {'time': t, 'synack': None, 'complete': None, 'server_seq': None}
            latest[(src, sport)] = key
        elif src == SERVER and sport == http_port and s and a:
            key = (dst, dport, (ack - 1) & 0xffffffff)
            if key in handshakes:
                h = handshakes[key]
                if h['synack'] is None:
                    h['synack'], h['server_seq'] = t, seq
        elif dst == SERVER and dport == http_port and a and not s:
            key = latest.get((src, sport))
            if key in handshakes:
                h = handshakes[key]
                if h['server_seq'] is not None and ack == (h['server_seq'] + 1) & 0xffffffff and h['complete'] is None:
                    h['complete'] = t
    by_ip = defaultdict(list)
    for (ip, port, seq), h in handshakes.items():
        by_ip[ip].append(h)
    rows = []
    for end in range(int(WINDOW), duration + 1):
        left = end - WINDOW
        for protocol in meta['protocols']:
            source_data = {'http': http, 'syn': syn, 'udp': udp}[protocol]
            for ip, observations in source_data.items():
                values = [v for v in observations if left <= v[0] < end]
                if not values:
                    continue
                row = dict(episode=meta['episode'], protocol=protocol, ip=ip, window_end=end)
                if protocol == 'http':
                    row.update(request_rate=len(values) / WINDOW,
                               burst_excess=burst_excess([v[0] for v in values], left),
                               requests_per_connection=len(values) / len({v[1] for v in values}))
                elif protocol == 'udp':
                    row.update(packet_rate=len(values) / WINDOW,
                               byte_rate=sum(v[1] for v in values) / WINDOW,
                               burst_excess=burst_excess([v[0] for v in values], left))
                else:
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
    return rows, {'episode': meta['episode'], 'captured_packets': packet_count,
                  'http_requests': sum(map(len, http.values())),
                  'syn_packets': sum(map(len, syn.values())),
                  'udp_packets': sum(map(len, udp.values())),
                  'rows': len(rows)}


def main():
    import csv
    root = Path(__file__).resolve().parent
    observed, stats = extract_episode(root.parent / '04_实验证据' / 'mixed')
    print(json.dumps(stats, ensure_ascii=False))
    def key(r):
        return r['protocol'], r['ip'], int(r['window_end'])
    # Only after extracting all features, open the reference for comparison.
    with (root / 'data/mlp/features.csv').open(encoding='utf8', newline='') as f:
        reference = {key(r): r for r in csv.DictReader(f) if r['episode'] == stats['episode']}
    assert {key(r) for r in observed} == set(reference) and len(reference) == len(observed)
    for r in observed:
        for name in FEATURES[r['protocol']]:
            value = float(reference[key(r)][name] or 'nan')
            assert (math.isnan(value) and math.isnan(r[name])) or math.isclose(
                value, r[name], abs_tol=1e-8), (key(r), name)
    print('OK: all features agree with the archived test windows.')


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O')
    main()
