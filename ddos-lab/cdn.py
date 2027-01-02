#!/usr/bin/env python3
"""Nginx CDN layer for the isolated d9 lab: edge cache + origin load balancing.

Client d9-client 10.99.0.10
  -> CDN edge d9-edge 10.99.0.50:80   Nginx proxy_cache, X-Forwarded-For overwrite
  -> origin d9-server 10.99.0.30:80   Nginx upstream round-robin + limit_req
  -> three HTTP backends 10.99.0.30:8081-8083

d9-server nftables drops direct TCP 80 and 8081-8083 from any source except the
edge, so clients cannot bypass or address the origin. Because the origin's L3
source for forwarded traffic is always the edge, per-client blacklisting is
enforced at the edge (nftables set inet d9_cdn blacklist in d9-edge).
"""
import argparse
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

import labctl as lab

BASE = Path(__file__).resolve().parent
RUN = BASE / 'run'
RESULTS = BASE / 'results'
PYTHON = str(BASE / '.venv/bin/python')
TEMPLATES = BASE / 'cdn'
EDGE_NS = 'd9-edge'
EDGE_IP = '10.99.0.50'
ORIGIN_IP = '10.99.0.30'
CLIENT_IP = '10.99.0.10'
BACKEND_PORTS = (8081, 8082, 8083)
OWNED = RUN / 'cdn-owned.json'
ORIGIN_BACKUP = RUN / 'cdn-origin-base.conf'
EDGE_LOG = RUN / 'cdn-edge-access.jsonl'
ORIGIN_LOG = RUN / 'access.jsonl'
# Cache lives under /tmp so the unprivileged Nginx worker can traverse it even
# when the repository sits below a 0750 home directory.
_TAG = hashlib.sha256(str(RUN).encode()).hexdigest()[:10]
CACHE_DIR = Path('/tmp') / f'd9-cdn-edge-cache-{_TAG}'
TMP_DIR = Path('/tmp') / f'd9-cdn-edge-tmp-{_TAG}'
EDGE_NFT = '''table inet d9_cdn {
 set blacklist { type ipv4_addr; flags timeout; timeout 60s; }
 counter blacklisted { }
 chain input {
  type filter hook input priority -10; policy accept;
  iifname "lo" accept
  ip saddr @blacklist counter name blacklisted drop
  tcp dport 80 accept
 }
}
'''


def origin_nft():
    return f'''table inet d9_cdn_origin {{
 counter origin_direct {{ }}
 chain input {{
  type filter hook input priority -20; policy accept;
  iifname "lo" accept
  ip saddr {EDGE_IP} accept
  tcp dport {{ 80, 8081, 8082, 8083 }} counter name origin_direct drop
 }}
}}
'''


def zones():
    return '\n'.join(
        f'    limit_req_zone $server_name zone=d9_{n}:1m rate={p["http_rps"]}r/s;'
        for n, p in lab.PROFILES.items())


def backends():
    return '\n'.join(f'        server {ORIGIN_IP}:{port};' for port in BACKEND_PORTS)


def render(template, values):
    text = (TEMPLATES / template).read_text(encoding='utf-8')
    for key, value in values.items():
        text = text.replace(key, value)
    return text


def owned():
    return OWNED.exists() and EDGE_NS in lab.existing()


def require_cdn():
    lab.require_up()
    if not owned():
        raise RuntimeError('CDN 未启动。请先运行 cdn.py up。')


def up():
    from auto_block import LIMIT
    lab.require_up()
    if OWNED.exists():
        if EDGE_NS in lab.existing():
            print(json.dumps({'cdn': 'already_up', **status()}, ensure_ascii=False))
            return
        OWNED.unlink()
    if EDGE_NS in lab.existing():
        raise RuntimeError(f'{EDGE_NS} 已存在但缺少归属记录，拒绝接管')
    RUN.mkdir(exist_ok=True)
    RESULTS.mkdir(exist_ok=True)
    OWNED.write_text(json.dumps({
        'namespace': EDGE_NS, 'edge_ip': EDGE_IP, 'origin_ip': ORIGIN_IP,
        'backend_ports': list(BACKEND_PORTS),
    }))
    try:
        lab.run(['ip', 'netns', 'add', EDGE_NS])
        lab.run(['sysctl', '-qw', 'net.ipv6.conf.all.disable_ipv6=1'], ns=EDGE_NS)
        lab.run(['ip', 'link', 'set', 'lo', 'up'], ns=EDGE_NS)
        lab.run(['ip', 'link', 'add', 'cdn0', 'type', 'veth', 'peer', 'name', 'host'], ns='d9-switch')
        lab.run(['ip', 'link', 'set', 'host', 'netns', EDGE_NS], ns='d9-switch')
        lab.run(['ip', 'link', 'set', 'host', 'name', 'eth0'], ns=EDGE_NS)
        lab.run(['ip', 'addr', 'add', EDGE_IP + '/24', 'dev', 'eth0'], ns=EDGE_NS)
        lab.run(['ip', 'link', 'set', 'eth0', 'up'], ns=EDGE_NS)
        lab.run(['ip', 'link', 'set', 'cdn0', 'master', 'br0'], ns='d9-switch')
        lab.run(['ip', 'link', 'set', 'cdn0', 'up'], ns='d9-switch')
        lab.run(['nft', '-f', '-'], ns=EDGE_NS, input=EDGE_NFT)
        lab.run(['nft', '-f', '-'], ns='d9-server', input=origin_nft())
        for port in BACKEND_PORTS:
            lab.background(f'cdn-backend-{port}', 'd9-server',
                           [PYTHON, BASE / 'services.py', 'http', ORIGIN_IP, str(port)])
        if not ORIGIN_BACKUP.exists():
            shutil.copyfile(RUN / 'nginx.conf', ORIGIN_BACKUP)
        (RUN / 'nginx.conf').write_text(render('nginx-origin.conf', {
            '@RUN@': str(RUN), '@ORIGIN_IP@': ORIGIN_IP,
            '@ZONES@': zones(), '@BACKENDS@': backends(),
        }), encoding='utf-8')
        lab.run(['nginx', '-t', '-p', str(RUN) + '/', '-c', RUN / 'nginx.conf'], ns='d9-server')
        lab.run(['nginx', '-s', 'reload', '-p', str(RUN) + '/', '-c', RUN / 'nginx.conf'], ns='d9-server')
        for path in (CACHE_DIR, TMP_DIR):
            path.mkdir(exist_ok=True)
            path.chmod(0o777)
        (RUN / 'cdn-edge.conf').write_text(render('nginx-edge.conf', {
            '@RUN@': str(RUN), '@EDGE_IP@': EDGE_IP, '@ORIGIN_IP@': ORIGIN_IP,
            '@CACHE@': str(CACHE_DIR), '@TMP@': str(TMP_DIR),
        }), encoding='utf-8')
        lab.run(['nginx', '-t', '-p', str(RUN) + '/', '-c', RUN / 'cdn-edge.conf'], ns=EDGE_NS)
        lab.background('cdn-edge-nginx', EDGE_NS,
                       ['nginx', '-p', str(RUN) + '/', '-c', RUN / 'cdn-edge.conf', '-g', 'daemon off;'])
        EDGE_LOG.touch(exist_ok=True)
        lab.background('cdn-auto-block', EDGE_NS, [
            PYTHON, BASE / 'auto_block.py',
            '--offset', str(EDGE_LOG.stat().st_size), '--limit', str(LIMIT),
            '--log', str(EDGE_LOG), '--namespace', EDGE_NS,
            '--table', 'inet d9_cdn', '--set', 'blacklist'])
        time.sleep(0.3)
        for _ in range(40):
            probe = lab.run(['curl', '-fsS', '--max-time', '1', f'http://{EDGE_IP}/health'],
                            ns='d9-client', check=False)
            if probe.returncode == 0:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError('CDN 边缘未就绪，请检查 run/cdn-edge-error.log')
        print(json.dumps(status(), ensure_ascii=False, indent=2))
    except Exception:
        down()
        raise


def down():
    if not OWNED.exists():
        print('CDN 未启用。')
        return
    if EDGE_NS in lab.existing():
        pids = [int(p) for p in lab.run(['ip', 'netns', 'pids', EDGE_NS]).stdout.split()]
        for sig in (signal.SIGTERM, signal.SIGKILL):
            for pid in pids:
                try:
                    os.kill(pid, sig)
                except ProcessLookupError:
                    pass
            if sig == signal.SIGTERM:
                time.sleep(0.2)
        lab.run(['ip', 'netns', 'delete', EDGE_NS])
    for port in BACKEND_PORTS:
        pid_file = RUN / f'cdn-backend-{port}.pid'
        if pid_file.exists():
            try:
                os.kill(int(pid_file.read_text()), signal.SIGTERM)
            except (ProcessLookupError, ValueError):
                pass
            pid_file.unlink(missing_ok=True)
    lab.run(['nft', 'delete', 'table', 'inet', 'd9_cdn_origin'], ns='d9-server', check=False)
    if ORIGIN_BACKUP.exists():
        if 'd9-server' in lab.existing():
            shutil.copyfile(ORIGIN_BACKUP, RUN / 'nginx.conf')
            lab.run(['nginx', '-t', '-p', str(RUN) + '/', '-c', RUN / 'nginx.conf'],
                    ns='d9-server', check=False)
            lab.run(['nginx', '-s', 'reload', '-p', str(RUN) + '/', '-c', RUN / 'nginx.conf'],
                    ns='d9-server', check=False)
        ORIGIN_BACKUP.unlink(missing_ok=True)
    for name in ('cdn-edge-nginx', 'cdn-auto-block'):
        (RUN / f'{name}.pid').unlink(missing_ok=True)
    OWNED.unlink(missing_ok=True)
    print('CDN 已停止，源站 Nginx 配置已恢复。')


def status():
    require_cdn()
    edge = lab.run(['curl', '-fsS', '--max-time', '2', f'http://{EDGE_IP}/health'],
                   ns='d9-client', check=False)
    direct = lab.run(['curl', '-sS', '--max-time', '1', f'http://{ORIGIN_IP}/health'],
                     ns='d9-client', check=False)
    state = {
        'cdn': 'up', 'namespaces': [EDGE_NS, 'd9-server'],
        'edge_ip': EDGE_IP, 'origin_ip': ORIGIN_IP,
        'backends': [f'{ORIGIN_IP}:{port}' for port in BACKEND_PORTS],
        'profile': (RUN / 'profile').read_text(),
        'edge_http_ok': edge.returncode == 0,
        'origin_direct_blocked': direct.returncode != 0,
    }
    if not state['edge_http_ok']:
        raise RuntimeError('CDN 边缘健康检查失败，请检查 run/cdn-edge-error.log')
    return state


def block(address, remove=False):
    require_cdn()
    ip = ipaddress.ip_address(address)
    if ip not in ipaddress.ip_network('10.99.0.0/24'):
        raise ValueError('仅接受实验子网内的 IP')
    verb = 'delete' if remove else 'add'
    spec = str(ip) if remove else f'{ip} timeout 60s'
    lab.run(['nft', '-f', '-'], ns=EDGE_NS,
            input=f'{verb} element inet d9_cdn blacklist {{ {spec} }}\n')


def counter(ns, table, name):
    data = json.loads(lab.run(['nft', '-j', 'list', 'counter', *table.split(), name], ns=ns).stdout)
    return next(x['counter']['packets'] for x in data['nftables'] if 'counter' in x)


def new_lines(path, offset):
    with Path(path).open('rb') as stream:
        stream.seek(offset)
        data = stream.read()
    rows = []
    for line in data.decode('utf-8', 'replace').splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows


def size(path):
    path = Path(path)
    return path.stat().st_size if path.exists() else 0


def curl(url, *, headers=(), timeout=2):
    args = ['curl', '--noproxy', '*', '-sS', '-D', '-', '-o', '/dev/null',
            '--max-time', str(timeout)]
    for header in headers:
        args += ['-H', header]
    args.append(url)
    return lab.run(args, ns='d9-client', check=False)


def parse_headers(stdout):
    blocks = [b for b in stdout.replace('\r\n', '\n').strip().split('\n\n') if b.strip()]
    if not blocks:
        return None, {}
    lines = blocks[-1].split('\n')
    parts = lines[0].split()
    status = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None
    headers = {}
    for line in lines[1:]:
        if ':' in line:
            key, value = line.split(':', 1)
            headers[key.strip().lower()] = value.strip()
    return status, headers


def verify(output):
    """Bounded functional check of the active CDN; writes evidence into output."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    require_cdn()
    checks = []

    def passed(name, detail):
        checks.append({'check': name, 'passed': True, 'detail': detail})
        print('PASS ' + name, flush=True)

    old_profile = (RUN / 'profile').read_text()
    captures = []

    def capture(ns, name):
        log_path = output / f'{name}-tcpdump.log'
        log = log_path.open('w')
        proc = subprocess.Popen(
            ['ip', 'netns', 'exec', ns, 'tcpdump', '-i', 'eth0', '-U', '-s', '0',
             '-w', str(output / f'{name}.pcap'), 'ip'], stdout=log, stderr=log)
        for _ in range(50):
            if 'listening on' in log_path.read_text():
                break
            if proc.poll() is not None:
                raise RuntimeError(f'tcpdump 启动失败: {name}')
            time.sleep(.1)
        else:
            raise RuntimeError(f'tcpdump 就绪超时: {name}')
        captures.append((proc, log))

    stamp = time.time_ns()
    try:
        lab.profile('medium')
        origin_offset, edge_offset = size(ORIGIN_LOG), size(EDGE_LOG)
        capture(EDGE_NS, 'edge')
        capture('d9-server', 'origin')

        url = f'http://{EDGE_IP}/health?cdn-probe={stamp}'
        first = curl(url)
        first_status, first_headers = parse_headers(first.stdout)
        second = curl(url)
        second_status, second_headers = parse_headers(second.stdout)
        assert first.returncode == 0 and first_status == 200, first
        assert second.returncode == 0 and second_status == 200, second
        assert first_headers.get('x-cdn-edge') == EDGE_IP
        assert first_headers.get('x-cache-status') in ('MISS', 'EXPIRED', 'BYPASS'), first_headers
        assert second_headers.get('x-cache-status') == 'HIT', second_headers
        passed('CDN 边缘缓存', {'first': first_headers.get('x-cache-status'),
                                'second': second_headers.get('x-cache-status')})

        seen = []
        for i in range(6):
            response = curl(f'http://{EDGE_IP}/health?cdn-round={stamp}-{i}',
                            headers=('Cache-Control: no-cache',))
            status, headers = parse_headers(response.stdout)
            assert response.returncode == 0 and status == 200, response
            seen.append(headers.get('x-backend-id'))
        distinct = sorted({value for value in seen if value})
        assert len(distinct) >= 2, seen
        passed('请求分发到多个后端', {'x_backend_id_sequence': seen, 'distinct': distinct})

        dropped_before = counter('d9-server', 'inet d9_cdn_origin', 'origin_direct')
        direct = curl(f'http://{ORIGIN_IP}/health', timeout=1)
        assert direct.returncode != 0, '直接访问源站意外成功'
        dropped_after = counter('d9-server', 'inet d9_cdn_origin', 'origin_direct')
        assert dropped_after > dropped_before, (dropped_before, dropped_after)
        spoof = curl(f'http://{EDGE_IP}/health?cdn-xff={stamp}',
                     headers=('X-Forwarded-For: 203.0.113.9',))
        assert spoof.returncode == 0 and parse_headers(spoof.stdout)[0] == 200
        origin_new = new_lines(ORIGIN_LOG, origin_offset)
        assert origin_new, '源站访问日志没有新增记录'
        assert all(row.get('peer') == EDGE_IP for row in origin_new), origin_new[:3]
        assert all(row.get('ip') == CLIENT_IP for row in origin_new), origin_new[:3]
        upstreams = sorted({row.get('upstream') for row in origin_new if row.get('upstream')})
        assert len(upstreams) >= 2, upstreams
        passed('源 IP 隐藏与转发来源校验', {
            'direct_origin_curl_exit': direct.returncode,
            'origin_direct_drops': dropped_after - dropped_before,
            'origin_peer_values': sorted({row.get('peer') for row in origin_new}),
            'origin_logged_client_ip': sorted({row.get('ip') for row in origin_new}),
            'spoofed_xff_ignored': True,
            'origin_upstreams': upstreams,
        })

        before = counter(EDGE_NS, 'inet d9_cdn', 'blacklisted')
        block(CLIENT_IP)
        try:
            blocked = curl(f'http://{EDGE_IP}/health?cdn-block={stamp}', timeout=1)
            assert blocked.returncode != 0, '黑名单客户端仍到达边缘'
            assert counter(EDGE_NS, 'inet d9_cdn', 'blacklisted') > before
        finally:
            block(CLIENT_IP, remove=True)
        restored = curl(f'http://{EDGE_IP}/health?cdn-restore={stamp}')
        assert restored.returncode == 0 and parse_headers(restored.stdout)[0] == 200
        passed('边缘黑名单及恢复', {'blocked_curl_exit': blocked.returncode,
                                    'blacklisted_counter_before': before})

        for proc, log in captures:
            proc.send_signal(signal.SIGINT)
            proc.wait(timeout=5)
            log.close()
        captures.clear()
        for name in ('edge', 'origin'):
            pcap = output / f'{name}.pcap'
            assert pcap.stat().st_size > 24, pcap
            summary = lab.run(['tcpdump', '-nn', '-tt', '-r', pcap], check=False)
            (output / f'{name}-packets.txt').write_text(summary.stdout)
        origin_text = (output / 'origin-packets.txt').read_text()
        assert EDGE_IP in origin_text, '源站抓包中没有边缘流量'
        passed('抓包证据', {'edge_pcap': 'edge.pcap', 'origin_pcap': 'origin.pcap',
                          'note': '源站抓包可看到客户端直连 SYN（被 nftables 丢弃、无响应），'
                                  '所有成功连接的另一端均为边缘 ' + EDGE_IP})

        for src, dest in ((RUN / 'cdn-edge.conf', output / 'nginx-edge.conf'),
                          (RUN / 'nginx.conf', output / 'nginx-origin.conf'),
                          (BASE / 'profiles.json', output / 'profiles.json'),
                          (EDGE_LOG, output / 'edge-access.jsonl'),
                          (ORIGIN_LOG, output / 'origin-access.jsonl')):
            shutil.copyfile(src, dest)
        report = {
            'utc': datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'), 'passed': True,
            'edge_ip': EDGE_IP, 'origin_ip': ORIGIN_IP,
            'backends': [f'{ORIGIN_IP}:{port}' for port in BACKEND_PORTS],
            'checks': checks,
            'scope': 'CDN 边缘缓存、请求分发、源站隐藏与边缘黑名单的功能检查；不代表防御效果对比',
        }
        (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n',
                                            encoding='utf-8')
        return report
    finally:
        for proc, log in captures:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
            log.close()
        try:
            if (RUN / 'profile').read_text() != old_profile:
                lab.profile(old_profile)
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('up', 'down', 'status', 'check'):
        sub.add_parser(name)
    for name in ('block', 'unblock'):
        sub.add_parser(name).add_argument('address')
    args = parser.parse_args()
    if sys.platform != 'linux' or os.geteuid() != 0:
        parser.error('请在 Ubuntu 内用 sudo 运行；Mac 上使用 ./lab cdn-...')
    try:
        if args.command == 'block':
            block(args.address)
        elif args.command == 'unblock':
            block(args.address, remove=True)
        elif args.command == 'status':
            print(json.dumps(status(), ensure_ascii=False, indent=2))
        elif args.command == 'check':
            stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            report = verify(RESULTS / ('cdn-check-' + stamp))
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            globals()[args.command]()
    except (RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        print(str(error), file=sys.stderr)
        if isinstance(error, subprocess.CalledProcessError):
            print(error.stderr, file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
