"""Tests of split independence, byte budgets, wire formats, and feature semantics."""
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import json
from build_mlp_dataset import plans
from mlp_common import dns_query, dns_response, reflected_query, syn_packet, checksum, events
from extract_mlp_features import extract_episode, burst


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schedule = plans()

    def test_split_is_episode_and_seed_disjoint(self):
        self.assertEqual(len(self.schedule), 60)
        seeds = {s: {p['normal_seed'] for p in self.schedule if p['split'] == s}
                 for s in ('train', 'validation', 'test')}
        self.assertFalse(seeds['train'] & seeds['test'])
        self.assertFalse(seeds['train'] & seeds['validation'])
        self.assertFalse(seeds['validation'] & seeds['test'])

    def test_paired_normal_clients_and_equal_attack_budgets(self):
        group = sorted([p for p in self.schedule if p['profile'] == 'mixed' and p['episode'].endswith('r00')],
                       key=lambda p: p['difficulty'])
        normals = [[a for a in p['actors'] if a['role'] == 'normal'] for p in group]
        self.assertEqual(normals[0], normals[1])
        self.assertEqual(normals[1], normals[2])
        for protocol in ('http', 'syn', 'udp'):
            budgets = []
            for p in group:
                actors = [a for a in p['actors'] if a['role'] == 'attack' and a['protocol'] == protocol]
                budget = 0
                for a in actors:
                    self.assertLessEqual(max(a['rates']), 200)
                    size = sum(28 + len(dns_response(dns_query(1, x))) for x in a['sizes']) / len(a['sizes']) if protocol == 'udp' else 1
                    budget += sum(a['rates']) / len(a['rates']) * size
                budgets.append(budget)
            self.assertAlmostEqual(budgets[0], budgets[1], places=4)
            self.assertAlmostEqual(budgets[1], budgets[2], places=4)

    def test_dns_is_local_only_and_actual_reflection_packet(self):
        from scapy.all import IP, TCP, UDP, DNS
        query = dns_query(9, 768)
        reply = dns_response(query)
        self.assertGreater(len(reply), len(query) * 10)
        self.assertEqual(DNS(reply).id, 9)
        self.assertEqual(DNS(reply).ancount, 1)
        self.assertIsNone(dns_response(query.replace(b'lab', b'com')))
        packet = IP(reflected_query('10.99.0.176', 9, 768))
        self.assertEqual(packet.src, '10.99.0.30')
        self.assertEqual(packet[UDP].sport, 9998)
        self.assertEqual(packet[UDP].dport, 53)
        syn = IP(syn_packet('10.99.0.128', 23456, 123))
        self.assertEqual(syn[TCP].seq, 123)
        self.assertEqual(int(syn[TCP].flags), 2)
        self.assertEqual(checksum(bytes(syn)[:20]), 0)

    def test_seeded_events_reproducible_but_not_periodic(self):
        a = {'seed': 7, 'rates': [10] * 40}
        first = events(a, 10)
        self.assertEqual(first, events(a, 10))
        self.assertGreater(len({round(b - a, 4) for a, b in zip(first, first[1:])}), 20)

    def test_burst_uses_entire_observation_window(self):
        self.assertAlmostEqual(burst([.01, .02], 0), 50)
        self.assertAlmostEqual(burst([.01, 1.01], 0), 25)

    def test_handshake_features_do_not_look_ahead_and_cover_is_not_attack(self):
        def packet(t, src, dst, sp, dp, syn, ack, seq, ackseq):
            return {'frame.time_epoch': str(t), 'ip.src': src, 'ip.dst': dst,
                    'tcp.srcport': str(sp), 'tcp.dstport': str(dp), 'tcp.flags.syn': str(syn),
                    'tcp.flags.ack': str(ack), 'tcp.seq_raw': str(seq), 'tcp.ack_raw': str(ackseq),
                    'udp.srcport': '', 'udp.dstport': '', 'ip.len': '40'}
        ip, cover, server = '10.99.0.128', '10.99.0.129', '10.99.0.30'
        captured = [packet(3.7, ip, server, 23000, 8081, True, False, 100, 0),
                    packet(3.8, server, ip, 8081, 23000, True, True, 200, 101),
                    packet(4.3, ip, server, 23001, 8081, True, False, 110, 0),
                    packet(4.4, server, ip, 8081, 23001, True, True, 210, 111),
                    packet(4.9, ip, server, 23000, 8081, False, True, 101, 201),
                    packet(5.1, ip, server, 23001, 8081, False, True, 111, 211),
                    packet(2, cover, server, 24000, 8081, True, False, 1, 0),
                    packet(2.01, server, cover, 8081, 24000, True, True, 10, 2),
                    packet(2.02, cover, server, 24000, 8081, False, True, 2, 11)]
        captured.sort(key=lambda p: float(p['frame.time_epoch']))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plan = {'start': 0, 'duration': 6, 'protocols': ['syn'], 'episode': 'unit',
                    'split': 'train', 'difficulty': 3,
                    'actors': [{'role': 'attack', 'protocol': 'syn', 'ip': ip},
                               {'role': 'attack', 'protocol': 'syn', 'ip': cover}]}
            (root / 'plan.json').write_text(json.dumps(plan))
            (root / 'attack-sent.jsonl').write_text(json.dumps({'time': 3.7, 'protocol': 'syn',
                'ip': ip, 'sent_bytes': 40, 'raw_syn_port': 23000, 'raw_syn_seq': 100}) + '\n')
            with patch('extract_mlp_features.packets', return_value=iter(captured)):
                rows, _ = extract_episode(root)
            early = next(r for r in rows if r['ip'] == ip and r['window_end'] == 5)
            later = next(r for r in rows if r['ip'] == ip and r['window_end'] == 6)
            self.assertEqual(early['handshake_completion'], 0)
            self.assertEqual(later['handshake_completion'], .5)
            self.assertTrue(all(r['label'] == 0 for r in rows if r['ip'] == cover))


if __name__ == '__main__':
    unittest.main()
