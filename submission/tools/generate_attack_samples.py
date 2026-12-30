"""Derive three difficulty levels from archived lab captures, without network I/O.

The output is a packet trace for offline analysis. Packet bytes come from the
recorded input. Only the capture timestamps and selected source groups change.
"""
import argparse
from collections import Counter
import hashlib
import ipaddress
import json
from pathlib import Path
import random
import struct


ROOT = Path(__file__).resolve().parent.parent
CAPTURES = ROOT / '04_实验证据'
SERVER = ipaddress.IPv4Address('10.99.0.30').packed
ATTACK_RANGES = {
    'http': range(80, 96),
    'syn': range(128, 160),
    'udp': range(176, 192),
}
LEVELS = {
    'easy': (1, 1.4),
    'medium': (3, 1.0),
    'hard': (12, 0.7),
}
MAX_FRAMES = 12_000


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_pcap(path):
    """Read the little-endian, microsecond Ethernet PCAPs in this archive."""
    with path.open('rb') as stream:
        header = stream.read(24)
        if len(header) != 24 or header[:4] != b'\xd4\xc3\xb2\xa1':
            raise ValueError(f'Unexpected PCAP encoding: {path}')
        if struct.unpack_from('<I', header, 20)[0] != 1:
            raise ValueError('Expected Ethernet link type')
        while record := stream.read(16):
            if len(record) != 16:
                raise ValueError('Truncated record header')
            sec, usec, length, original_length = struct.unpack('<IIII', record)
            if length > 65_535 or original_length < length:
                raise ValueError('Invalid packet length')
            frame = stream.read(length)
            if len(frame) != length:
                raise ValueError('Truncated packet')
            yield sec + usec / 1_000_000, frame


def attack_frames(path, protocol):
    candidates = []
    for timestamp, frame in read_pcap(path):
        if len(frame) < 34 or frame[12:14] != b'\x08\x00' or frame[30:34] != SERVER:
            continue
        number = frame[29] if frame[26:29] == b'\x0a\x63\x00' else -1
        if number not in ATTACK_RANGES[protocol]:
            continue
        if frame[23] != (17 if protocol == 'udp' else 6):
            continue
        candidates.append((timestamp, frame, number))
    if not candidates or len(candidates) > MAX_FRAMES:
        raise ValueError(f'Unexpected source capture size for {protocol}')
    return candidates


def write_pcap(path, frames, stretch):
    first = frames[0][0]
    # Retain the original capture date. Transform only relative timing.
    start = int(first * 1_000_000)
    with path.open('xb') as stream:
        stream.write(struct.pack('<IHHiIII', 0xa1b2c3d4, 2, 4, 0, 0, 65_535, 1))
        for when, frame, _ in frames:
            micros = start + round((when - first) * stretch * 1_000_000)
            sec, usec = divmod(micros, 1_000_000)
            stream.write(struct.pack('<IIII', sec, usec, len(frame), len(frame)))
            stream.write(frame)


def generate(output, seed, captures=CAPTURES):
    if output.exists():
        raise FileExistsError(f'Use a new output directory: {output}')
    output.mkdir(parents=True)
    results = []
    for protocol in ATTACK_RANGES:
        source = captures / (protocol + '.pcap')
        candidates = attack_frames(source, protocol)
        by_source = Counter(number for _, _, number in candidates)
        ordered = [ip for ip, _ in by_source.most_common()]
        if len(ordered) < 3:
            raise ValueError(f'Too few recorded sources for {protocol}')
        for level, (count, stretch) in LEVELS.items():
            # The seed only resolves equal-count source ties. All frames retain
            # their original bytes and relative order within each source.
            rng = random.Random(f'{seed}:{protocol}:{level}')
            grouped = {}
            for ip in ordered:
                grouped.setdefault(by_source[ip], []).append(ip)
            ranks = []
            for frequency in sorted(grouped, reverse=True):
                tied = grouped[frequency]
                rng.shuffle(tied)
                ranks.extend(tied)
            chosen = set(ranks[:count])
            sample = [record for record in candidates if record[2] in chosen]
            target = output / f'{protocol}-{level}.pcap'
            write_pcap(target, sample, stretch)
            results.append({
                'protocol': protocol, 'level': level, 'source': source.name,
                'source_sha256': sha256(source), 'output': target.name,
                'output_sha256': sha256(target), 'frames': len(sample),
                'source_ip_count': len(chosen), 'time_scale': stretch,
                'duration_seconds': round((sample[-1][0] - sample[0][0]) * stretch, 3),
            })
    (output / 'manifest.json').write_text(json.dumps({
        'format': 'derived_offline_pcap', 'seed': seed, 'network_packets_sent': 0,
        'samples': results,
    }, indent=2) + '\n', encoding='utf8')
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New directory for nine PCAPs')
    parser.add_argument('--seed', type=int, default=20261230)
    parser.add_argument('--capture-dir', type=Path, default=CAPTURES,
                        help='Directory containing the three archived PCAPs')
    args = parser.parse_args()
    for row in generate(args.output, args.seed, args.capture_dir):
        print(f"{row['output']}  {row['frames']} frames  {row['source_ip_count']} sources")


if __name__ == '__main__':
    main()
