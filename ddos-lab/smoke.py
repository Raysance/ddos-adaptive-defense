#!/usr/bin/env python3
"""A bounded integration check. No trained-policy/effectiveness claims."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import traceback

import labctl as lab


def python_in(ns, source):
    return lab.run([lab.PYTHON, '-c', source], ns=ns).stdout


def counter(name):
    data = json.loads(lab.run(['nft', '-j', 'list', 'counter', 'inet', 'd9', name], ns='d9-server').stdout)
    return next(x['counter']['packets'] for x in data['nftables'] if 'counter' in x)


def main():
    if os.geteuid() != 0:
        raise SystemExit('请使用 sudo .venv/bin/python smoke.py')
    lab.require_up()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    output = lab.RESULTS / ('smoke-' + stamp)
    output.mkdir(parents=True)
    checks = []
    capture = None
    old_profile = (lab.RUN / 'profile').read_text()
    root_firewall = lab.run(['nft', '-j', 'list', 'ruleset']).stdout
    root_routes = lab.run(['ip', '-j', 'route']).stdout

    def passed(name, detail):
        checks.append({'check': name, 'passed': True, 'detail': detail})
        print('PASS ' + name, flush=True)

    try:
        for ns in lab.NAMES:
            for version in ('-4', '-6'):
                assert not lab.run(['ip', version, 'route', 'show', 'default'], ns=ns).stdout.strip(), ns
        for role in lab.HOSTS:
            ns = 'd9-' + role
            interfaces = json.loads(lab.run(['ip', '-j', 'link'], ns=ns).stdout)
            assert {x['ifname'] for x in interfaces} == {'lo', 'eth0'}
            r = lab.run(['ip', 'route', 'get', '1.1.1.1'], ns=ns, check=False)
            assert r.returncode != 0  # Route lookup only, sends no external packet.
        passed('网络隔离', '四个节点只有内部接口；无 IPv4/IPv6 默认路由；公网地址路由查询失败')
        for role, address in lab.HOSTS.items():
            if role != 'client':
                lab.run(['ping', '-c', '1', '-W', '1', address], ns='d9-client')
        passed('内部连通性', '客户端可到达测试端、服务器和本地 DNS 反射节点')

        with (output / 'tcpdump.log').open('w') as capture_log:
            capture = subprocess.Popen(['ip', 'netns', 'exec', 'd9-server', 'tcpdump',
                                        '-i', 'eth0', '-U', '-s', '0', '-w', str(output / 'traffic.pcap')],
                                       stdout=capture_log, stderr=capture_log)
        for _ in range(30):
            if 'listening on' in (output / 'tcpdump.log').read_text():
                break
            if capture.poll() is not None:
                raise RuntimeError('tcpdump 启动失败')
            time.sleep(0.1)
        else:
            raise RuntimeError('tcpdump 就绪超时')

        lab.profile('medium')
        result = json.loads(python_in('d9-client', '''
import json, requests
s=requests.Session(); s.trust_env=False
r=s.get('http://10.99.0.30/health', timeout=2)
p=s.post('http://10.99.0.30/work', data='test', timeout=2)
print(json.dumps({'get':r.status_code,'post':p.status_code,'body':r.json()}))
'''))
        assert result['get'] == 200 and result['post'] == 200
        passed('HTTP GET/POST', result)

        # Same path and rules for probes as any normal request; no allowlist.
        before = counter('blacklisted')
        lab.block('10.99.0.10')
        try:
            blocked = lab.run(['curl', '-sS', '--max-time', '1', 'http://10.99.0.30/health'], ns='d9-client', check=False)
            assert blocked.returncode != 0 and counter('blacklisted') > before
        finally:
            lab.block('10.99.0.10', remove=True)
        lab.run(['curl', '-fsS', '--max-time', '2', 'http://10.99.0.30/health'], ns='d9-client')
        passed('黑名单及恢复', '同一个正常客户端封禁后超时，解封后恢复；封禁计数增加')

        before = counter('invalid_http')
        python_in('d9-attack', '''
from scapy.all import IP, UDP, Raw, send
send(IP(dst='10.99.0.30')/UDP(dport=80)/Raw(b'invalid-http-over-udp'), verbose=False)
''')
        assert counter('invalid_http') > before
        passed('协议过滤', 'UDP 到 HTTP 80 端口的测试包被 nftables 丢弃')

        for mode in ('syn', 'udp'):
            result = lab.run([lab.PYTHON, lab.BASE / 'traffic.py', mode, '--seconds', '1', '--rate', '8'], ns='d9-attack')
            (output / (mode + '.json')).write_text(result.stdout)
            assert sum(json.loads(result.stdout)['counts'].values()) > 0
        time.sleep(0.3)
        log = lab.RUN / 'udp-received.jsonl'
        received = [json.loads(s) for s in log.read_text().splitlines()]
        run_started = datetime.strptime(stamp, '%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc).timestamp()
        assert any(r['time'] >= run_started and r['source'] == '10.99.0.40' and r['bytes'] > 500 for r in received)
        passed('SYN 与本地 UDP 反射', '发出了带伪造内网源地址的 SYN；服务器收到了本地 DNS 的放大响应')

        lab.profile('loose')
        lab.profile('strict')
        result = json.loads(python_in('d9-client', '''
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import json, requests
def one(_):
    try:
        s=requests.Session(); s.trust_env=False
        with s:
            return s.get('http://10.99.0.30/health', timeout=2).status_code
    except requests.RequestException:
        return 'error'
with ThreadPoolExecutor(max_workers=8) as pool:
    print(json.dumps(dict(Counter(str(x) for x in pool.map(one, range(60))))))
'''))
        assert int(result.get('200', 0)) > 0 and int(result.get('429', 0)) > 0, result
        assert result.get('error', 0) == 0, result
        passed('三档切换与 HTTP 限速', result)
        lab.profile(old_profile)

        capture.send_signal(signal.SIGINT)
        capture.wait(timeout=5)
        capture = None
        from pcap_features import extract
        rows = extract(output / 'traffic.pcap')
        assert sum(r['pps'] for r in rows) > 0
        assert sum(r['udp_packets'] for r in rows) > 0
        assert sum(r['syn_packets'] for r in rows) > 0
        (output / 'features.json').write_text(json.dumps(rows, indent=2))
        lab.run([lab.PYTHON, lab.BASE / 'pcap_features.py', output / 'traffic.pcap', '--csv', output / 'features.csv'])
        # Ubuntu 26.04's packaged tshark AppArmor profile allows stdin, but
        # does not grant arbitrary home-directory file reads. Keep it intact.
        with (output / 'traffic.pcap').open('rb') as stream:
            subprocess.run(['tshark', '-r', '-', '-c', '1'], stdin=stream,
                           capture_output=True, check=True)
        passed('抓包与特征提取', {'incoming_packets': sum(r['pps'] for r in rows), 'seconds': len(rows),
                                      'fields': ['PPS', 'protocol counts', 'source IP entropy', 'SYN/ACK ratio']})
        import numpy as np
        import pandas, sklearn, matplotlib, psutil, scapy
        from qtable import state_index, update
        q = np.zeros((81, 3), dtype=np.float32)
        s = state_index(2, 2, 2, 2)
        assert s == 80
        update(q, s, 1, 2, 0, terminal=True)
        assert abs(float(q[s, 1]) - 0.2) < 1e-6
        passed('Python 与 Q-learning 基础', {'states': 81, 'actions': 3, 'numpy': np.__version__,
                                            'pandas': pandas.__version__, 'sklearn': sklearn.__version__,
                                            'scapy': scapy.__version__, 'trained': False})
        assert root_firewall == lab.run(['nft', '-j', 'list', 'ruleset']).stdout
        assert root_routes == lab.run(['ip', '-j', 'route']).stdout
        passed('VM 主网络未变', '默认命名空间的路由和 nftables 规则与检查前一致')
    except Exception as exc:
        checks.append({'check': '异常', 'passed': False, 'detail': str(exc), 'traceback': traceback.format_exc()})
        print(traceback.format_exc(), flush=True)
    finally:
        if capture and capture.poll() is None:
            capture.send_signal(signal.SIGINT)
            capture.wait(timeout=5)
        try:
            if (lab.RUN / 'profile').read_text() != old_profile:
                lab.profile(old_profile)
        except Exception as exc:
            checks.append({'check': '恢复原档位', 'passed': False, 'detail': str(exc)})
        report = {'utc': stamp, 'passed': all(x['passed'] for x in checks), 'checks': checks,
                  'scope': '环境连通性和功能检查；不代表强化学习训练或防御性能对照实验完成'}
        (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(json.dumps({'passed': report['passed'], 'report': str(output / 'report.json')}, ensure_ascii=False))
        raise SystemExit(0 if report['passed'] else 1)


def cdn_main():
    """Functional check of an active CDN layer (`cdn.py up` already running)."""
    if os.geteuid() != 0:
        raise SystemExit('请使用 sudo .venv/bin/python smoke.py --cdn')
    import cdn
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    output = lab.RESULTS / ('cdn-smoke-' + stamp)
    try:
        report = cdn.verify(output)
    except Exception as exc:
        output.mkdir(parents=True, exist_ok=True)
        report = {'utc': stamp, 'passed': False,
                  'checks': [{'check': '异常', 'passed': False, 'detail': str(exc),
                              'traceback': traceback.format_exc()}],
                  'scope': 'CDN 功能检查'}
        (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(traceback.format_exc(), flush=True)
    print(json.dumps({'passed': report['passed'], 'report': str(output / 'report.json')},
                     ensure_ascii=False))
    raise SystemExit(0 if report['passed'] else 1)


if __name__ == '__main__':
    if '--cdn' in sys.argv[1:]:
        cdn_main()
    else:
        main()
