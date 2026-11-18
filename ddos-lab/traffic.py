#!/usr/bin/env python3
"""Bounded traffic for the fixed, isolated course topology only."""
import argparse
from collections import Counter
import json
import os
import subprocess
import time


def main():
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['normal', 'http', 'syn', 'udp'])
    p.add_argument('--seconds', type=float, default=5)
    p.add_argument('--rate', type=float, default=10)
    a = p.parse_args()
    if not 0 < a.seconds <= 30 or not 0 < a.rate <= 1000:
        p.error('单次时长须为 0–30 秒，速率须为 0–1000 次/秒（不含 0）。')
    ns = subprocess.check_output(['ip', 'netns', 'identify', str(os.getpid())], text=True).strip()
    expected = 'd9-client' if a.mode == 'normal' else 'd9-attack'
    if ns != expected:
        p.error(f'必须在 {expected} 内运行；目标地址固定为本地实验地址。')
    counts = Counter()
    if a.mode in ('normal', 'http'):
        import requests
        session = requests.Session()
        session.trust_env = False
    else:
        from scapy.all import DNS, DNSQR, IP, TCP, UDP, conf
        sock = conf.L3socket(iface='eth0')
    start = time.monotonic()
    sent = 0
    try:
        while time.monotonic() - start < a.seconds:
            due = start + sent / a.rate
            if due > time.monotonic():
                time.sleep(min(due - time.monotonic(), max(0, start + a.seconds - time.monotonic())))
            if time.monotonic() - start >= a.seconds:
                break
            if a.mode in ('normal', 'http'):
                try:
                    response = session.get('http://10.99.0.30/work', timeout=1)
                    counts[str(response.status_code)] += 1
                except requests.RequestException:
                    counts['error'] += 1
            elif a.mode == 'syn':
                packet = IP(src=f'10.99.0.{100 + sent % 100}', dst='10.99.0.30') / TCP(
                    sport=20000 + sent % 40000, dport=80, flags='S', seq=sent)
                sock.send(packet)
                counts['sent_syn'] += 1
            else:
                packet = IP(src='10.99.0.30', dst='10.99.0.40') / UDP(sport=9999, dport=53) / DNS(
                    id=sent % 65536, rd=1, qd=DNSQR(qname='lab.test.', qtype='TXT'))
                sock.send(packet)
                counts['sent_dns_query'] += 1
            sent += 1
    finally:
        if a.mode in ('normal', 'http'):
            session.close()
        else:
            sock.close()
    elapsed = time.monotonic() - start
    print(json.dumps({'mode': a.mode, 'seconds': round(elapsed, 3),
                      'actual_rate': round(sent / elapsed, 2), 'counts': dict(counts)}))


if __name__ == '__main__':
    main()
