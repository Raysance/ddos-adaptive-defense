"""Local read-only dashboard for the ubuntu Multipass guest."""
import json
import subprocess
import time
import webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

GUEST = """
import json,subprocess,time
def cpu():
    v=list(map(int,open('/proc/stat').readline().split()[1:9]))
    return sum(v),sum(v[3:5])
a,b=cpu()
time.sleep(.4)
c,d=cpu()
mem={r.split(':')[0]:int(r.split()[1]) for r in open('/proc/meminfo')}
out=subprocess.run(['sudo','-n','ip','netns','exec','d9-server','nft','-j','list','table','inet','d9'],capture_output=True)
items=json.loads(out.stdout)['nftables'] if out.returncode==0 else []
counts={r['counter']['name']:r['counter']['packets'] for r in items if 'counter' in r}
print(json.dumps(dict(cpu=round(100*(1-(d-b)/max(1,c-a)),1),
    memory=round(100*(1-mem['MemAvailable']/mem['MemTotal']),1),
    drops=counts.get('blacklisted'),syn=counts.get('syn_dropped'),
    udp=counts.get('udp_dropped'),invalid=counts.get('invalid_http'),ok=True)))
"""
def snapshot():
    try:
        return json.loads(subprocess.check_output(
            ['multipass','exec','ubuntu','--','python3','-c',GUEST],
            stderr=subprocess.DEVNULL,timeout=8))
    except (OSError, subprocess.SubprocessError,ValueError):
        return {'ok':False}

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get('Host') != '127.0.0.1:%s'%self.server.server_port:
            return self.send_error(403)
        if self.path=='/':
            mime='text/html; charset=utf-8'
            body=Path(__file__).with_name('index.html').read_bytes().replace(
                b"connect-src 'none'",b"connect-src 'self'",1)
        elif self.path=='/status':
            mime='application/json'
            if time.monotonic()>=self.server.refresh:
                self.server.data=json.dumps(snapshot()).encode()
                self.server.refresh=time.monotonic()+1
            body=self.server.data
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(body)

if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        server.refresh=0
        url='http://127.0.0.1:%s/'%server.server_port
        print(url,'  Ctrl+C 停止演示',flush=True)
        webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
