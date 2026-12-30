"""Protocol-specific responses for the isolated server and recorded input check."""
from contextlib import contextmanager
import ipaddress
import json
import os
from pathlib import Path
import subprocess

from evaluate import PROTOCOLS
from mlp_common import HTTP_PORT, UDP_PORT, SERVER
from qlearning.q_policy_v2 import RISK_EDGES

NET = ipaddress.IPv4Network('10.99.0.0/24')
TABLE = 'd9_decisions'


def decisions(ips, scores, actions):
    return [dict(ip=ip, risk=round(float(score), 8), tier=int(action),
                 block=bool(action == 2 and score >= RISK_EDGES[-1]))
            for ip, score, action in zip(ips, scores, actions, strict=True)]


def log_to_redis(socket, source, second, rows):
    """Append one decision batch to a local, bounded log. No remote connections."""
    if socket is None:
        return
    if source not in ('live', 'capture') or not Path(socket).is_socket():
        raise ValueError('Expected a local Redis socket and a known source')
    key = 'd9:' + source
    payload = json.dumps(dict(second=second, decisions=rows), separators=(',', ':'))
    cmd = ['redis-cli', '-e', '-s', str(socket), '--raw']
    subprocess.run(cmd + ['-x', 'RPUSH', key], input=payload, text=True,
                   check=True, capture_output=True, timeout=2)
    subprocess.run(cmd + ['LTRIM', key, '-3600', '-1'], check=True,
                   capture_output=True, timeout=2)


def require_server():
    """Never modify the host, the client, or a namespace with an uplink."""
    ns = Path('/run/netns/d9-server')
    if os.geteuid() != 0 or not ns.exists() or not ns.samefile('/proc/self/ns/net'):
        raise RuntimeError('Only supported in the project d9-server network namespace')
    addresses = json.loads(subprocess.check_output(['ip', '-j', 'addr', 'show']))
    if {a['ifname'] for a in addresses} != {'lo', 'eth0'}:
        raise RuntimeError('Unexpected network interfaces')
    ips = {i['local'] for a in addresses if a['ifname'] == 'eth0'
           for i in a['addr_info'] if i['family'] == 'inet'}
    if ips != {SERVER} or any(subprocess.check_output(['ip', fam, 'route', 'show', 'default'])
                               for fam in ('-4', '-6')):
        raise RuntimeError('Check the private server address and isolation')
    subprocess.run(['nft', 'list', 'table', 'inet', 'd9'], check=True, capture_output=True)


def init_rules(port):
    match = {'http': f'tcp dport {port}',
             'syn': f'tcp dport {port} tcp flags & (syn|ack) == syn',
             'udp': f'udp dport {UDP_PORT}'}
    batch = [f'create table inet {TABLE}',
             f'add chain inet {TABLE} input {{ type filter hook input priority -20; policy accept; }}']
    for p in PROTOCOLS:
        batch.append(f'add set inet {TABLE} deny_{p} {{ type ipv4_addr; flags timeout; timeout 3s; }}')
        batch.append(f'add rule inet {TABLE} input ip daddr {SERVER} {match[p]} ip saddr @deny_{p} counter drop')
    return batch


def update(rows, *, live=False):
    batch = [] if live else init_rules(HTTP_PORT)
    expected = {}
    for p in PROTOCOLS:
        ips = {ipaddress.IPv4Address(d['ip']) for d in rows[p] if d['block']}
        if any(ip not in NET or ip in (NET.network_address, NET.broadcast_address)
               or str(ip) == SERVER for ip in ips):
            raise ValueError('Invalid source in lab record')
        expected[p] = set(map(str, ips))
        batch.append(f'flush set inet {TABLE} deny_{p}')
        if ips:
            items = ', '.join(sorted(expected[p]))
            batch.append(f'add element inet {TABLE} deny_{p} {{ {items} }}')
    if live:
        require_server()
    prefix = [] if live else ['sudo', '-n', 'unshare', '--net', '--']
    proc = subprocess.run(prefix + ['sh', '-ec', f'nft -f - && nft -j list table inet {TABLE}'],
                          input='\n'.join(batch) + '\n', text=True, capture_output=True, timeout=3)
    if proc.returncode:
        raise RuntimeError('nftables: ' + proc.stderr.strip())
    objects = json.loads(proc.stdout)['nftables']
    actual = {}
    for o in objects:
        if 'set' in o:
            items = o['set'].get('elem', [])
            actual[o['set']['name'][5:]] = {
                i if isinstance(i, str) else i['elem']['val'] for i in items}
    if actual != expected or sum('rule' in o for o in objects) != len(PROTOCOLS):
        raise RuntimeError('Unexpected nftables address sets or rules')
    return sum(map(len, actual.values()))


@contextmanager
def live_rules():
    require_server()
    subprocess.run(['nft', '-f', '-'], input='\n'.join(init_rules(80)) + '\n',
                   check=True, text=True)
    try:
        yield
    finally:
        subprocess.run(['nft', 'delete', 'table', 'inet', TABLE], check=True)
