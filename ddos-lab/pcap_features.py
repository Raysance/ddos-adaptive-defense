#!/usr/bin/env python3
"""One-second bins of IPv4 packets arriving at the protected server."""
import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from scapy.all import IP, TCP, UDP, ICMP, PcapReader


def extract(path):
    buckets = defaultdict(list)
    first = None
    with PcapReader(str(path)) as reader:
        for packet in reader:
            if IP not in packet or packet[IP].dst != '10.99.0.30':
                continue
            ts = float(packet.time)
            if first is None:
                first = math.floor(ts)
            buckets[math.floor(ts) - first].append((
                packet[IP].src, len(packet),
                'tcp' if TCP in packet else 'udp' if UDP in packet else 'icmp' if ICMP in packet else 'other',
                int(TCP in packet and bool(packet[TCP].flags & 2)),
                int(TCP in packet and bool(packet[TCP].flags & 16))))
    rows = []
    for sec in range(max(buckets, default=-1) + 1):
        values = buckets[sec]
        n = len(values)
        sources = Counter(v[0] for v in values)
        protocols = Counter(v[2] for v in values)
        syn = sum(v[3] for v in values)
        ack = sum(v[4] for v in values)
        rows.append({'second': sec, 'pps': n, 'mean_frame_bytes': sum(v[1] for v in values) / n if n else 0,
                     'src_ip_entropy_bits': -sum((c/n)*math.log2(c/n) for c in sources.values()) if n else 0,
                     **{k + '_packets': protocols[k] for k in ('tcp', 'udp', 'icmp', 'other')},
                     'syn_packets': syn, 'ack_packets': ack, 'syn_ack_ratio': syn / ack if ack else None})
    return rows


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('pcap')
    p.add_argument('--csv')
    a = p.parse_args()
    rows = extract(a.pcap)
    if a.csv and rows:
        with open(a.csv, 'w', newline='') as out:
            writer = csv.DictWriter(out, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps({'seconds': len(rows), 'incoming_packets': sum(r['pps'] for r in rows), 'rows': rows}, indent=2))
