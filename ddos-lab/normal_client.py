"""Independent normal HTTP/TCP/DNS clients; records outcomes for later RL feedback."""
import argparse
import asyncio
import contextlib
import json
import random
import socket
import struct
import time
from pathlib import Path
from mlp_common import (SERVER, UDP_PORT, check_plan, require_namespace, events, until,
                        http_actor, tcp_connect, dns_query, dns_response, log_json,
                        scheduled_events, synchronize_start, payload_size)
from mlp_services import dns_peers


async def tcp_actor(actor, plan, output):
    active = set()
    async for scheduled in scheduled_events(actor, plan, output):
        if len(active) < 32:
            task = asyncio.create_task(tcp_connect(actor['ip'], output, scheduled))
            active.add(task)
            task.add_done_callback(active.discard)
        else:
            log_json(output, {'time': time.time(), 'protocol': 'syn', 'ip': actor['ip'],
                              'success': False, 'error': 'generator_concurrency_bound', 'latency': None})
    if active:
        await asyncio.gather(*active)


async def users(plan, path, plan_path=None):
    require_namespace('normal')
    if plan_path:
        await synchronize_start(plan, plan_path, 'users')
    with Path(path).open('w', buffering=1) as output:
        await asyncio.gather(*(http_actor(a, plan, output) if a['protocol'] == 'http'
                               else tcp_actor(a, plan, output)
                               for a in plan['actors'] if a['role'] == 'normal' and a['protocol'] != 'udp'))


async def dns_user(plan, path, plan_path=None):
    """Victim performs legitimate DNS lookups; incoming replies resemble reflected replies."""
    require_namespace('server')
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((SERVER, UDP_PORT))
    sock.setblocking(False)
    loop = asyncio.get_running_loop()
    if plan_path:
        await synchronize_start(plan, plan_path, 'dns-user')
    pending = {}
    next_id = 0
    with Path(path).open('w', buffering=1) as output:
        def finish(key, success, error=None):
            if key not in pending:
                return
            started, expected, scheduled = pending.pop(key)
            log_json(output, {'time': started, 'protocol': 'udp', 'ip': key[0],
                              'success': success, 'error': error, 'latency': time.time() - started,
                              'schedule_lag': started - scheduled})
        async def reader():
            while True:
                try:
                    data, peer = await asyncio.wait_for(loop.sock_recvfrom(sock, 4096), .1)
                    if len(data) >= 2:
                        key = (peer[0], struct.unpack('!H', data[:2])[0])
                        if key in pending and data == pending[key][1]:
                            finish(key, time.time() - pending[key][0] <= 1)
                except asyncio.TimeoutError:
                    pass
                for key in list(pending):
                    if time.time() - pending[key][0] > 1:
                        finish(key, False, 'timeout')
        async def actor_run(actor):
            nonlocal next_id
            rng = random.Random(actor['seed'] + 19)
            async for scheduled in scheduled_events(actor, plan, output):
                next_id = (next_id + 1) & 65535
                query = dns_query(next_id, payload_size(actor, rng))
                key = (actor['ip'], next_id)
                pending[key] = (time.time(), dns_response(query), scheduled)
                await loop.sock_sendto(sock, query, (actor['ip'], 53))
        task = asyncio.create_task(reader())
        try:
            await asyncio.gather(*(actor_run(a) for a in plan['actors']
                                   if a['role'] == 'normal' and a['protocol'] == 'udp'))
            await until(plan['start'] + plan['duration'] + 1.1)
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            for key in list(pending):
                finish(key, False, 'end_of_observation')
            sock.close()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['users', 'dns-user', 'dns-peers'])
    p.add_argument('--plan')
    p.add_argument('--output')
    a = p.parse_args()
    if a.mode == 'dns-peers':
        asyncio.run(dns_peers('normal'))
    else:
        plan = json.loads(Path(a.plan).read_text())
        check_plan(plan)
        asyncio.run((users if a.mode == 'users' else dns_user)(plan, a.output, a.plan))
