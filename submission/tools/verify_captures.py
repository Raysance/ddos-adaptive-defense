"""Recompute one-second server-side counts from the four archived PCAPs."""
import csv
from pathlib import Path

from pcap_features import extract

ARCHIVE = Path(__file__).resolve().parent.parent / '04_实验证据'


def compare(path, rows):
    with path.open(encoding='utf8', newline='') as f:
        saved = list(csv.DictReader(f))
    if len(saved) != len(rows):
        raise ValueError(f'Unexpected row count in {path.name}')
    for idx, (a, b) in enumerate(zip(saved, rows), 1):
        for k, v in b.items():
            if isinstance(v, float):
                if abs(float(a[k]) - v) <= 1e-9:
                    continue
            if a[k] != ('' if v is None else str(v)):
                raise ValueError(f'{path.name} row {idx} field {k}')


def main():
    early = ARCHIVE / 'preflight-20261112'
    compare(early / 'features.csv', extract(early / 'traffic.pcap'))
    print('Sample      Packets     TCP     UDP     Peak PPS     Max H (bits)')
    rows = []
    for name in ('http', 'syn', 'udp', 'mixed'):
        path = ARCHIVE / ('mixed/traffic.pcap' if name == 'mixed' else name + '.pcap')
        sample = extract(path)
        rows.extend(dict(sample=name, **row) for row in sample)
        n, tcp, udp = (sum(r[key] for r in sample) for key in ('pps', 'tcp_packets', 'udp_packets'))
        peak = max(r['pps'] for r in sample)
        entropy = max(r['src_ip_entropy_bits'] for r in sample)
        print(f'{name.upper():<8}{n:>11}{tcp:>8}{udp:>8}{peak:>13}{entropy:>17.3f}')
    compare(ARCHIVE / 'captures.csv', rows)
    print('OK: preflight and all four PCAPs agree with the counters.')


if __name__ == '__main__':
    main()
