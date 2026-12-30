#!/usr/bin/env python3
"""Manage only the d9-* namespaces owned by this project."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

BASE = Path(__file__).resolve().parent
RUN = BASE / 'run'
RESULTS = BASE / 'results'
PYTHON = str(BASE / '.venv/bin/python')
HOSTS = {'client': '10.99.0.10', 'attack': '10.99.0.20',
         'server': '10.99.0.30', 'reflector': '10.99.0.40'}
NAMES = ['d9-switch'] + ['d9-' + n for n in HOSTS]
PROFILES = json.loads((BASE / 'profiles.json').read_text())


def run(args, *, ns=None, input=None, check=True):
    if ns:
        args = ['ip', 'netns', 'exec', ns, *map(str, args)]
    return subprocess.run(list(map(str, args)), input=input, text=True,
                          capture_output=True, check=check)


def existing():
    return {x.split()[0] for x in run(['ip', 'netns', 'list']).stdout.splitlines()}


def owned():
    p = RUN / 'owned.json'
    return p.exists() and json.loads(p.read_text()) == {'namespaces': NAMES}


def require_up():
    if not owned() or not set(NAMES).issubset(existing()):
        raise RuntimeError('实验网络未启动。请先运行 up。')


def background(name, ns, args):
    with (RUN / f'{name}.log').open('ab') as log:
        proc = subprocess.Popen(['ip', 'netns', 'exec', ns, *map(str, args)],
                                stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                start_new_session=True)
    (RUN / f'{name}.pid').write_text(str(proc.pid))
    time.sleep(0.15)
    if proc.poll() is not None:
        raise RuntimeError(f'{name} 启动失败，请检查 {RUN / (name + ".log")}')


def nginx_config():
    zones = '\n'.join(
        f'limit_req_zone $server_name zone=d9_{n}:1m rate={p["http_rps"]}r/s;'
        for n, p in PROFILES.items())
    return f'''worker_processes 1;
pid {RUN}/nginx.pid;
error_log {RUN}/nginx-error.log warn;
events {{ worker_connections 1024; }}
http {{
    {zones}
    log_format lab escape=json '{{"time":$msec,"ip":"$remote_addr","status":$status,"request_time":$request_time}}';
    access_log {RUN}/access.jsonl lab;
    server {{
        listen 10.99.0.30:80;
        server_name lab.test;
        limit_req_status 429;
        location / {{
            include {RUN}/active-limit.conf;
            proxy_pass http://127.0.0.1:8080;
            proxy_http_version 1.1;
            proxy_set_header Connection close;
            proxy_buffering off;
        }}
    }}
}}
'''


def write_http_profile(name):
    p = PROFILES[name]
    (RUN / 'active-limit.conf').write_text(
        f'limit_req zone=d9_{name} burst={p["http_burst"]} nodelay;\n')


def profile(name, reload=True):
    require_up()
    p = PROFILES[name]
    old = (RUN / 'active-limit.conf').read_text() if (RUN / 'active-limit.conf').exists() else None
    write_http_profile(name)
    try:
        run(['nginx', '-t', '-p', str(RUN) + '/', '-c', RUN / 'nginx.conf'], ns='d9-server')
        # One nft transaction; preserve blacklist and all unrelated rules.
        run(['nft', '-f', '-'], ns='d9-server', input=f'''
flush chain inet d9 syn_limit
flush chain inet d9 udp_limit
add rule inet d9 syn_limit limit rate over {p['syn_pps']}/second burst {p['syn_burst']} packets counter name syn_dropped drop
add rule inet d9 udp_limit limit rate over {p['udp_kbytes_s']} kbytes/second burst {p['udp_kbytes_s']} kbytes counter name udp_dropped drop
''')
        if reload:
            run(['nginx', '-s', 'reload', '-p', str(RUN) + '/', '-c', RUN / 'nginx.conf'], ns='d9-server')
            time.sleep(0.2)
        (RUN / 'profile').write_text(name)
    except Exception:
        if old is not None:
            (RUN / 'active-limit.conf').write_text(old)
        raise
    print(json.dumps({'profile': name, **p}, ensure_ascii=False))


def up():
    from auto_block import LIMIT
    if set(NAMES) & existing():
        require_up()
        status()
        return
    RUN.mkdir(exist_ok=True)
    RESULTS.mkdir(exist_ok=True)
    (RUN / 'owned.json').write_text(json.dumps({'namespaces': NAMES}))
    try:
        for ns in NAMES:
            run(['ip', 'netns', 'add', ns])
            run(['sysctl', '-qw', 'net.ipv6.conf.all.disable_ipv6=1'], ns=ns)
            run(['ip', 'link', 'set', 'lo', 'up'], ns=ns)
        run(['ip', 'link', 'add', 'br0', 'type', 'bridge'], ns='d9-switch')
        run(['ip', 'link', 'set', 'br0', 'up'], ns='d9-switch')
        for i, (name, address) in enumerate(HOSTS.items()):
            ns = 'd9-' + name
            peer = f'p{i}'
            # Create both ends inside the switch namespace, then move one.
            run(['ip', 'link', 'add', peer, 'type', 'veth', 'peer', 'name', 'host'], ns='d9-switch')
            run(['ip', 'link', 'set', 'host', 'netns', ns], ns='d9-switch')
            run(['ip', 'link', 'set', 'host', 'name', 'eth0'], ns=ns)
            run(['ip', 'addr', 'add', address + '/24', 'dev', 'eth0'], ns=ns)
            run(['ip', 'link', 'set', 'eth0', 'up'], ns=ns)
            run(['ip', 'link', 'set', peer, 'master', 'br0'], ns='d9-switch')
            run(['ip', 'link', 'set', peer, 'up'], ns='d9-switch')
        run(['nft', '-f', '-'], ns='d9-server', input='''
table inet d9 {
 set blacklist { type ipv4_addr; flags timeout; timeout 60s; }
 counter blacklisted { }
 counter invalid_http { }
 counter syn_dropped { }
 counter udp_dropped { }
 chain syn_limit { }
 chain udp_limit { }
 chain input {
  type filter hook input priority -10; policy accept;
  iifname "lo" accept
  ip saddr @blacklist counter name blacklisted drop
  ct state invalid counter drop
  udp dport 80 counter name invalid_http drop
  tcp flags & (syn|ack) == syn jump syn_limit
  meta l4proto udp jump udp_limit
 }
}
''')
        # Baseline requirement: 50 SYN/s per source, with a documented burst.
        run(['iptables', '-w', '-N', 'D9_RATE'], ns='d9-server')
        run(['iptables', '-w', '-A', 'INPUT', '-i', 'eth0', '-p', 'tcp', '--syn', '-j', 'D9_RATE'], ns='d9-server')
        run(['iptables', '-w', '-A', 'D9_RATE', '-m', 'hashlimit', '--hashlimit-above', '50/second',
             '--hashlimit-burst', '100', '--hashlimit-mode', 'srcip', '--hashlimit-name', 'd9_syn', '-j', 'DROP'], ns='d9-server')
        (RUN / 'nginx.conf').write_text(nginx_config())
        profile('medium', reload=False)
        background('backend', 'd9-server', [PYTHON, BASE / 'services.py', 'http'])
        background('udp-sink', 'd9-server', [PYTHON, BASE / 'services.py', 'sink'])
        background('reflector', 'd9-reflector', [PYTHON, BASE / 'services.py', 'dns'])
        log = RUN / 'access.jsonl'
        log.touch(exist_ok=True)
        background('auto-block', 'd9-server',
                   [PYTHON, BASE / 'auto_block.py', log.stat().st_size, LIMIT])
        background('nginx-launcher', 'd9-server', ['nginx', '-p', str(RUN) + '/', '-c', RUN / 'nginx.conf', '-g', 'daemon off;'])
        status()
    except Exception:
        down()
        raise


def down():
    if not owned():
        if set(NAMES) & existing():
            raise RuntimeError('发现同名网络但缺少本项目归属记录，拒绝删除。')
        print('实验网络已停止。')
        return
    for ns in reversed(NAMES):
        if ns not in existing():
            continue
        pids = [int(p) for p in run(['ip', 'netns', 'pids', ns]).stdout.split()]
        for sig in (signal.SIGTERM, signal.SIGKILL):
            for pid in pids:
                try:
                    os.kill(pid, sig)
                except ProcessLookupError:
                    pass
            if sig == signal.SIGTERM:
                time.sleep(0.2)
        run(['ip', 'netns', 'delete', ns])
    (RUN / 'owned.json').unlink(missing_ok=True)
    for p in RUN.glob('*.pid'):
        p.unlink(missing_ok=True)
    print('实验网络已停止，结果和日志保留。')


def status():
    require_up()
    probe = run(['curl', '-fsS', '--max-time', '2', 'http://10.99.0.30/health'], ns='d9-client', check=False)
    state = {'namespaces': NAMES, 'hosts': HOSTS,
             'profile': (RUN / 'profile').read_text(), 'http_ok': probe.returncode == 0,
             'default_routes': {n: run(['ip', 'route', 'show', 'default'], ns=n).stdout.strip() for n in NAMES}}
    print(json.dumps(state, ensure_ascii=False, indent=2))
    if probe.returncode:
        raise RuntimeError('HTTP 健康检查失败，请检查 run/ 日志。')


def block(address, remove=False):
    require_up()
    ip = ipaddress.ip_address(address)
    if ip not in ipaddress.ip_network('10.99.0.0/24'):
        raise ValueError('仅接受实验子网内的 IP')
    verb = 'delete' if remove else 'add'
    spec = str(ip) if remove else f'{ip} timeout 60s'
    run(['nft', '-f', '-'], ns='d9-server', input=f'{verb} element inet d9 blacklist {{ {spec} }}\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    for c in ('up', 'down', 'status'):
        sub.add_parser(c)
    sub.add_parser('profile').add_argument('name', choices=PROFILES)
    for c in ('block', 'unblock'):
        sub.add_parser(c).add_argument('address')
    args = parser.parse_args()
    if sys.platform != 'linux' or os.geteuid() != 0:
        parser.error('请在 Ubuntu 内用 sudo 运行；Mac 上使用 ./lab。')
    try:
        if args.command == 'profile':
            profile(args.name)
        elif args.command in ('block', 'unblock'):
            block(args.address, args.command == 'unblock')
        else:
            globals()[args.command]()
    except (RuntimeError, ValueError, subprocess.CalledProcessError) as e:
        print(str(e), file=sys.stderr)
        if isinstance(e, subprocess.CalledProcessError):
            print(e.stderr, file=sys.stderr)
        sys.exit(1)
