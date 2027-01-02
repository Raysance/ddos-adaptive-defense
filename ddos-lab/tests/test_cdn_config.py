"""Static checks of rendered CDN templates and the origin firewall policy."""
import unittest

import cdn


class CdnConfigTests(unittest.TestCase):
    def test_origin_template_renders_all_tokens(self):
        text = cdn.render('nginx-origin.conf', {
            '@RUN@': '/tmp/run', '@ORIGIN_IP@': '10.99.0.30',
            '@ZONES@': cdn.zones(), '@BACKENDS@': cdn.backends(),
        })
        self.assertNotIn('@', text)
        self.assertIn('upstream d9_backends', text)
        self.assertEqual(text.count('        server 10.99.0.30:'), len(cdn.BACKEND_PORTS))
        for port in cdn.BACKEND_PORTS:
            self.assertIn(f'        server 10.99.0.30:{port};', text)
        self.assertIn('limit_req_zone', text)
        self.assertIn('proxy_pass http://d9_backends;', text)
        self.assertIn('"ip":"$http_x_forwarded_for"', text)
        self.assertIn('"peer":"$remote_addr"', text)
        self.assertIn('include /tmp/run/active-limit.conf;', text)

    def test_edge_template_renders_cache_and_origin_only(self):
        text = cdn.render('nginx-edge.conf', {
            '@RUN@': '/tmp/run', '@EDGE_IP@': '10.99.0.50', '@ORIGIN_IP@': '10.99.0.30',
            '@CACHE@': '/tmp/d9-cdn-edge-cache', '@TMP@': '/tmp/d9-cdn-edge-tmp',
        })
        self.assertIn('/tmp/d9-cdn-edge-cache', text)
        self.assertIn('/tmp/d9-cdn-edge-tmp', text)
        self.assertNotIn('@', text)
        self.assertIn('listen 10.99.0.50:80;', text)
        self.assertIn('proxy_cache d9_cdn_cache;', text)
        self.assertIn('X-Cache-Status', text)
        self.assertIn('proxy_set_header X-Forwarded-For $remote_addr;', text)
        self.assertIn('proxy_pass http://d9_origin;', text)
        self.assertIn('server 10.99.0.30:80;', text)
        for port in cdn.BACKEND_PORTS:
            self.assertNotIn(f':{port}', text)

    def test_origin_firewall_only_accepts_edge_for_http_ports(self):
        text = cdn.origin_nft()
        self.assertIn('ip saddr 10.99.0.50 accept', text)
        self.assertIn('tcp dport { 80, 8081, 8082, 8083 }', text)
        self.assertIn('counter name origin_direct drop', text)
        self.assertIn('iifname "lo" accept', text)

    def test_edge_firewall_has_blacklist(self):
        self.assertIn('set blacklist { type ipv4_addr; flags timeout; timeout 60s; }', cdn.EDGE_NFT)
        self.assertIn('ip saddr @blacklist counter name blacklisted drop', cdn.EDGE_NFT)


if __name__ == '__main__':
    unittest.main()
