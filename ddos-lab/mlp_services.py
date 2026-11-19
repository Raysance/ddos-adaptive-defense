"""Small real HTTP/DNS services used only inside d9m-* namespaces."""
import argparse
import asyncio
import contextlib
import hashlib
import json
import signal
import time
from pathlib import Path
from mlp_common import SERVER, HTTP_PORT, POOLS, dns_response, require_namespace, log_json


class DNSPeer(asyncio.DatagramProtocol):
    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, address):
        # Both ordinary DNS replies and reflected replies return only to the victim.
        if address[0] != SERVER:
            return
        response = dns_response(data)
        if response is not None:
            self.transport.sendto(response, address)


async def dns_peers(role):
    require_namespace('normal' if role == 'normal' else 'reflector')
    transports = []
    loop = asyncio.get_running_loop()
    for ip in POOLS[role + '_udp']:
        t, _ = await loop.create_datagram_endpoint(DNSPeer, local_addr=(ip, 53))
        transports.append(t)
    try:
        await asyncio.Future()
    finally:
        for t in transports:
            t.close()


async def http_service(path):
    require_namespace('server')
    output = Path(path).open('a', buffering=1)
    count = 0
    async def client(reader, writer):
        nonlocal count
        count += 1
        conn = count
        peer = writer.get_extra_info('peername')
        try:
            while True:
                header = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 30)
                started = time.time()
                first = header.split(b'\r\n', 1)[0].split()
                if len(first) != 3 or first[0] not in (b'GET', b'POST') or first[1] != b'/work':
                    break
                length = 0
                for line in header.split(b'\r\n'):
                    if line.lower().startswith(b'content-length:'):
                        length = int(line.split(b':', 1)[1])
                if not 0 <= length <= 65536:
                    break
                log_json(output, {'time': started, 'ip': peer[0], 'port': peer[1],
                                  'connection': conn, 'method': first[0].decode(), 'body_bytes': length})
                await asyncio.wait_for(reader.readexactly(length), 1)
                hashlib.pbkdf2_hmac('sha256', b'course-lab', b'fixed-salt', 1000)
                body = b'{"ok":true}\n'
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n'
                             + f'Content-Length: {len(body)}\r\nConnection: keep-alive\r\n\r\n'.encode() + body)
                await writer.drain()
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError, ValueError):
            pass
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()
    server = await asyncio.start_server(client, SERVER, HTTP_PORT, backlog=256)
    async with server:
        await server.serve_forever()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['http', 'reflector'])
    parser.add_argument('--log')
    args = parser.parse_args()
    asyncio.run(http_service(args.log) if args.mode == 'http' else dns_peers('attack'))
