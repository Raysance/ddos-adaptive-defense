#!/usr/bin/env python3
"""Small local services; the DNS responder never forwards to external DNS."""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import sys
import time

RUN = Path(__file__).resolve().parent / 'run'


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    backend_id = '127.0.0.1:8080'

    def do_GET(self):
        if self.path.split('?')[0] == '/work':
            # A repeatable CPU workload. Calibrate its cost before experiments.
            hashlib.pbkdf2_hmac('sha256', b'course-lab', b'fixed-salt', 20000)
        body = b'{"ok":true,"service":"d9-backend"}\n'
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Backend-Id', self.backend_id)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get('Content-Length', '0'))
        if length > 65536:
            self.send_error(413)
            self.close_connection = True
            return
        self.rfile.read(length)
        self.do_GET()

    def log_message(self, *_):
        pass


def http(host='127.0.0.1', port=8080):
    Handler.backend_id = f'{host}:{port}'
    ThreadingHTTPServer((host, port), Handler).serve_forever()


def sink():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(('10.99.0.30', 9999))
    with (RUN / 'udp-received.jsonl').open('a', buffering=1) as out:
        while True:
            data, peer = s.recvfrom(65535)
            out.write(json.dumps({'time': time.time(), 'source': peer[0], 'bytes': len(data)}) + '\n')


def dns():
    from scapy.layers.dns import DNS, DNSQR, DNSRR
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(('10.99.0.40', 53))
    while True:
        data, peer = s.recvfrom(4096)
        try:
            query = DNS(data)
            if query.qr or not query.haslayer(DNSQR):
                continue
            question = query[DNSQR]
            allowed = question.qname.lower() == b'lab.test.' and question.qtype == 16
            reply = DNS(id=query.id, qr=1, aa=1, rd=query.rd, ra=0, qd=question,
                        rcode=0 if allowed else 3)
            if allowed:
                reply.an = DNSRR(rrname=b'lab.test.', type='TXT', ttl=0,
                                 rdata=[b'local-lab-' + b'x' * 180] * 4)
            s.sendto(bytes(reply), peer)
        except (ValueError, IndexError, OSError):
            continue


if __name__ == '__main__':
    if sys.argv[1] == 'http':
        # Optional host/port allow the CDN experiment to run several backends.
        http(sys.argv[2] if len(sys.argv) > 2 else '127.0.0.1',
             int(sys.argv[3]) if len(sys.argv) > 3 else 8080)
    else:
        {'sink': sink, 'dns': dns}[sys.argv[1]]()
