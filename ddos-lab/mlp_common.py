"""Shared, bounded wire-format and client utilities for the isolated MLP lab."""
import asyncio
import contextlib
import ipaddress
import json
import math
import os
from pathlib import Path
import random
import socket
import struct
import subprocess
import time

SERVER = '10.99.0.30'
HTTP_PORT = 8081
UDP_PORT = 9998
PREFIX = 'd9m-'
BASE = Path(__file__).resolve().parent
PYTHON = str(BASE / '.venv/bin/python')
POOLS = {
    'normal_http': [f'10.99.0.{i}' for i in range(40, 48)],
    'normal_syn': [f'10.99.0.{i}' for i in range(48, 56)],
    'normal_udp': [f'10.99.0.{i}' for i in range(56, 64)],
    'attack_http': [f'10.99.0.{i}' for i in range(80, 96)],
    'attack_syn': [f'10.99.0.{i}' for i in range(128, 160)],
    'attack_udp': [f'10.99.0.{i}' for i in range(176, 192)],
}
FEATURES = {
    'http': ['request_rate', 'burst_excess', 'requests_per_connection'],
    'syn': ['syn_rate', 'handshake_completion', 'syn_retransmission_ratio'],
    'udp': ['packet_rate', 'byte_rate', 'burst_excess'],
}
FEATURE_VERSION = 'v2-fano-excess'
MAX_SCHEDULE_LAG = .05


def require_namespace(role):
    ns = subprocess.check_output(['ip', 'netns', 'identify', str(os.getpid())], text=True).strip()
    if ns != PREFIX + role:
        raise RuntimeError(f'Requires {PREFIX + role}; refusing to send outside the lab')
    if subprocess.check_output(['ip', 'route', 'show', 'default'], text=True).strip():
        raise RuntimeError('Lab namespace must not have a default route')


def check_plan(plan):
    if not 5 <= plan['duration'] <= 30:
        raise ValueError('An episode must last 5–30 seconds')
    if len(plan['actors']) > 64:
        raise ValueError('Too many sources')
    for a in plan['actors']:
        key = a['role'] + '_' + a['protocol']
        if a['ip'] not in POOLS[key]:
            raise ValueError('Source outside fixed lab pool')
        if any(not 0 <= x <= 200 for x in a['rates']):
            raise ValueError('Rate outside bounded lab envelope')
        if not a['rates'] or any(not math.isfinite(x) for x in a['rates']):
            raise ValueError('Missing or nonfinite rates')
        if a.get('rate_interpolation') == 'linear' and len(a['rates']) < 2:
            raise ValueError('Linear interpolation requires at least two rate knots')
        if 'payload_range' in a:
            low, high = a['payload_range']
            if not 64 <= low <= a['payload_mode'] <= high <= 1200:
                raise ValueError('Payload outside bounded local DNS envelope')


def events(actor, duration):
    """Seeded Poisson schedule; v2 uses thinning of a linearly interpolated intensity."""
    rng = random.Random(actor['seed'])
    linear = actor.get('rate_interpolation') == 'linear'
    count = len(actor['rates']) - int(linear)
    dt = duration / count
    output = []
    for i in range(count):
        left = actor['rates'][i]
        right = actor['rates'][i + 1] if linear else left
        rate = max(left, right)
        if rate <= 0:
            continue
        t = i * dt + rng.expovariate(rate)
        while t < (i + 1) * dt:
            intensity = left + (right - left) * (t / dt - i)
            if not linear or rng.random() * rate <= intensity:
                output.append(t)
            if len(output) > 10000:
                raise ValueError('Per-source event bound exceeded')
            t += rng.expovariate(rate)
    return output


async def until(epoch):
    await asyncio.sleep(max(0, epoch - time.time()))


async def synchronize_start(plan, path, worker):
    """Finish Python imports before the parent releases the common start time."""
    if not plan.get('start_barrier'):
        return
    root = Path(path).parent
    (root / ('ready-' + worker)).touch()
    for _ in range(3000):
        if (root / 'start.json').exists():
            plan['start'] = json.loads((root / 'start.json').read_text())['start']
            return
        await asyncio.sleep(.01)
    raise TimeoutError('Parent did not release the experiment start barrier')


def payload_size(actor, rng):
    if 'payload_range' not in actor:
        return rng.choice(actor['sizes'])
    low, high = actor['payload_range']
    return max(low, min(high, round(rng.triangular(low, high, actor['payload_mode']))))


def expired_event(actor, plan, scheduled, output, now=None):
    now = time.time() if now is None else now
    if now - scheduled <= MAX_SCHEDULE_LAG and now < plan['start'] + plan['duration']:
        return False
    log_json(output, {'time': now, 'protocol': actor['protocol'], 'ip': actor['ip'],
                      'success': False, 'sent': False, 'latency': None,
                      'error': 'generator_deadline_missed', 'scheduled_time': scheduled,
                      'schedule_lag': max(0, now - scheduled)})
    return True


async def scheduled_events(actor, plan, output):
    for offset in events(actor, plan['duration']):
        scheduled = plan['start'] + offset
        await until(scheduled)
        if not expired_event(actor, plan, scheduled, output):
            yield scheduled


def log_json(file, record):
    file.write(json.dumps(record, separators=(',', ':')) + '\n')


async def http_actor(actor, plan, output):
    rng = random.Random(actor['seed'] + 91)
    queue = asyncio.Queue(maxsize=64)
    async def worker(worker_id):
        reader = writer = None
        used = remaining = 0
        async def close():
            nonlocal reader, writer
            if writer:
                writer.close()
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(writer.wait_closed(), .2)
            reader = writer = None
        try:
            while True:
                scheduled = await queue.get()
                if scheduled is None:
                    break
                if expired_event(actor, plan, scheduled, output):
                    continue
                started = time.time()
                status = 0
                error = None
                try:
                    if writer is None or used >= remaining:
                        await close()
                        reader, writer = await asyncio.wait_for(asyncio.open_connection(
                            SERVER, HTTP_PORT, local_addr=(actor['ip'], 0)), 1.0)
                        used = 0
                        remaining = rng.randint(*actor['reuse'])
                    if expired_event(actor, plan, scheduled, output):
                        continue
                    method = 'POST' if rng.random() < .2 else 'GET'
                    body = b'x' * payload_size(actor, rng) if method == 'POST' else b''
                    request = (f'{method} /work HTTP/1.1\r\nHost: lab.test\r\n'
                               f'Content-Length: {len(body)}\r\nConnection: keep-alive\r\n\r\n').encode() + body
                    writer.write(request)
                    await writer.drain()
                    header = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 1.0)
                    status = int(header.split(b' ')[1])
                    length = next(int(s.split(b':', 1)[1]) for s in header.split(b'\r\n')
                                  if s.lower().startswith(b'content-length:'))
                    response = await asyncio.wait_for(reader.readexactly(length), 1.0)
                    if response != b'{"ok":true}\n':
                        raise ValueError('Unexpected business response')
                    used += 1
                except Exception as exc:
                    error = type(exc).__name__
                    await close()
                log_json(output, {'time': started, 'protocol': 'http', 'ip': actor['ip'],
                                  'latency': time.time() - started, 'status': status,
                                  'success': status == 200 and error is None and time.time() - started <= 1,
                                  'error': error, 'schedule_lag': started - scheduled})
        finally:
            await close()
    workers = [asyncio.create_task(worker(i)) for i in range(4)]
    async for scheduled in scheduled_events(actor, plan, output):
        if queue.full():
            log_json(output, {'time': time.time(), 'protocol': 'http', 'ip': actor['ip'],
                              'success': False, 'error': 'generator_queue_full', 'latency': None})
        else:
            queue.put_nowait(scheduled)
    for _ in workers:
        await queue.put(None)
    await asyncio.gather(*workers)


async def tcp_connect(ip, output, scheduled=None):
    started = time.time()
    ok = False
    error = None
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(
            SERVER, HTTP_PORT, local_addr=(ip, 0)), 1.0)
        ok = True
        writer.close()
        with contextlib.suppress(Exception):
            await writer.wait_closed()
    except Exception as exc:
        error = type(exc).__name__
    log_json(output, {'time': started, 'protocol': 'syn', 'ip': ip,
                      'success': ok, 'error': error, 'latency': time.time() - started,
                      'schedule_lag': started - scheduled if scheduled is not None else 0})


def checksum(data):
    if len(data) % 2:
        data += b'\0'
    total = sum(struct.unpack('!' + 'H' * (len(data) // 2), data))
    while total >> 16:
        total = (total & 65535) + (total >> 16)
    return (~total) & 65535


def raw_ip(src, dst, proto, payload, ident):
    a, b = socket.inet_aton(src), socket.inet_aton(dst)
    header = struct.pack('!BBHHHBBH4s4s', 0x45, 0, 20 + len(payload), ident & 65535,
                         0, 64, proto, 0, a, b)
    header = header[:10] + struct.pack('!H', checksum(header)) + header[12:]
    return header + payload


def syn_packet(src, port, seq):
    header = struct.pack('!HHIIBBHHH', port, HTTP_PORT, seq, 0, 5 << 4, 2, 8192, 0, 0)
    pseudo = socket.inet_aton(src) + socket.inet_aton(SERVER) + struct.pack('!BBH', 0, 6, len(header))
    header = header[:16] + struct.pack('!H', checksum(pseudo + header)) + header[18:]
    return raw_ip(src, SERVER, 6, header, seq)


def dns_query(ident, size):
    if not isinstance(size, int) or not 64 <= size <= 1200:
        raise ValueError('DNS payload must be an integer in [64, 1200]')
    labels = [f's{size}'.encode(), b'lab', b'test']
    name = b''.join(bytes([len(s)]) + s for s in labels) + b'\0'
    return struct.pack('!HHHHHH', ident, 0x100, 1, 0, 0, 0) + name + struct.pack('!HH', 16, 1)


def dns_response(query):
    if len(query) < 24 or query[2] & 0x80:
        return None
    try:
        n = query[12]
        size = int(query[14:13 + n])
        if not 64 <= size <= 1200:
            return None
        if query[13 + n:] != b'\x03lab\x04test\0\0\x10\0\x01':
            return None
        parts = []
        while size:
            k = min(250, size)
            parts.append(bytes([k]) + b'x' * k)
            size -= k
        txt = b''.join(parts)
        return (query[:2] + struct.pack('!HHHHH', 0x8180, 1, 1, 0, 0) + query[12:]
                + struct.pack('!HHHIH', 0xc00c, 16, 1, 0, len(txt)) + txt)
    except (ValueError, IndexError):
        return None


def reflected_query(reflector, ident, size):
    query = dns_query(ident, size)
    udp = struct.pack('!HHHH', UDP_PORT, 53, 8 + len(query), 0) + query
    return raw_ip(SERVER, reflector, 17, udp, ident)
