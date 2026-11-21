"""Tests of split independence, byte budgets, wire formats, and feature semantics."""
import math
import random
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import json
from build_mlp_dataset import plans, runtime_plan
from mlp_common import dns_query, dns_response, reflected_query, syn_packet, checksum, events, payload_size, expired_event
from traffic_profiles import mean_rate, mode_schedule, switching_shape, MODE_DWELL_SECONDS, udp_cost
from extract_mlp_features import extract_episode, burst, burst_excess


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schedule = plans()

    def test_runtime_schedules_separate_roles_and_hide_master_seeds(self):
        master = self.schedule[0] | {'start': 0.0}
        for role in ('normal', 'attack'):
            actual = runtime_plan(master, role)
            self.assertEqual(set(actual), {'start', 'duration', 'start_barrier', 'actors'})
            self.assertTrue(all(a['role'] == role for a in actual['actors']))
            self.assertEqual(actual['actors'], [a for a in master['actors'] if a['role'] == role])

    def test_split_is_episode_and_seed_disjoint(self):
        self.assertEqual(len(self.schedule), 180)
        for split, count in (('train', 108), ('validation', 36), ('test', 36)):
            self.assertEqual(sum(p['split'] == split for p in self.schedule), count)
            for difficulty in (1, 2, 3):
                self.assertEqual({p['pattern'] for p in self.schedule if p['split'] == split and p['difficulty'] == difficulty}, {'switching'})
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
                    budget += mean_rate(a) * (udp_cost(a) if protocol == 'udp' else 1)
                budgets.append(budget)
                self.assertAlmostEqual(budget, actors[0]['episode_target_mean'], places=4)
            self.assertAlmostEqual(budgets[0], budgets[1], places=4)
            self.assertAlmostEqual(budgets[1], budgets[2], places=4)

    def test_udp_budget_uses_actual_reply_bytes_and_normal_source_targets(self):
        actor = {'payload_range': [64, 1200], 'payload_mode': 700}
        rng = random.Random(901)
        observed = [28 + len(dns_response(dns_query(0, payload_size(actor, rng)))) for _ in range(10000)]
        self.assertAlmostEqual(sum(observed) / len(observed), udp_cost(actor), delta=8)
        for plan in self.schedule:
            for a in plan['actors']:
                if a['protocol'] != 'udp':
                    continue
                self.assertLessEqual(max(a['rates']), 100 if a['role'] == 'normal' else 200)
                if a['role'] == 'normal':
                    self.assertAlmostEqual(mean_rate(a) * udp_cost(a), a['target_byte_rate'], places=4)
                    self.assertGreaterEqual(a['target_byte_rate'], 128)
                    self.assertLessEqual(a['target_byte_rate'], 8192)

    def test_unified_process_reproducible_and_covers_long_and_switching_runs(self):
        observed = set()
        for seed in range(100):
            segments = mode_schedule(random.Random(seed), 16)
            self.assertEqual(segments, mode_schedule(random.Random(seed), 16))
            self.assertEqual(segments[0]['start'], 0)
            self.assertEqual(segments[-1]['end'], 16)
            observed.add(segments[0]['mode'] if len(segments) == 1 else 'mixed')
            for segment in segments:
                self.assertGreater(segment['end'], segment['start'])
                self.assertGreaterEqual(segment['sampled_dwell_seconds'], MODE_DWELL_SECONDS[0])
                self.assertLessEqual(segment['sampled_dwell_seconds'], MODE_DWELL_SECONDS[1])
            for left, right in zip(segments, segments[1:]):
                self.assertEqual(left['end'], right['start'])
                self.assertNotEqual(left['mode'], right['mode'])
        self.assertEqual(observed, {'steady', 'pulse', 'mixed'})
        values, segments = switching_shape(random.Random(17), 16)
        self.assertEqual((values, segments), switching_shape(random.Random(17), 16))
        self.assertEqual(len(values), 161)
        self.assertTrue(all(math.isfinite(x) and x > 0 for x in values))

    def test_source_allocation_is_separate_from_temporal_modes(self):
        for plan in self.schedule:
            if plan['profile'] != 'mixed' or not plan['episode'].endswith('r00'):
                continue
            for protocol in ('http', 'syn', 'udp'):
                actors = [a for a in plan['actors'] if a['role'] == 'attack' and a['protocol'] == protocol]
                self.assertEqual(len(actors), {1: 2, 2: 4, 3: 12}[plan['difficulty']])
                active_per_knot = [sum(rate > 0 for rate in knot) for knot in zip(*(a['rates'] for a in actors))]
                self.assertEqual(set(active_per_knot), {min(len(actors), 6)})
                # Members of one protocol share the mode process; IP rotation is independent.
                self.assertTrue(all(a['mode_segments'] == actors[0]['mode_segments'] for a in actors))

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

    def test_dispersion_does_not_treat_one_packet_as_a_flood(self):
        self.assertEqual(burst_excess([], 0), 0)
        self.assertEqual(burst_excess([.01], 0), 0)
        self.assertAlmostEqual(burst_excess([.01, .02], 0), 1)
        self.assertAlmostEqual(burst_excess([.01] * 100, 0), 99)
        self.assertEqual(burst_excess([i * .1 + .01 for i in range(50)], 0), 0)

    def test_continuous_payloads_preserve_local_wire_contract(self):
        from scapy.all import IP, UDP, DNS
        actor = {'payload_range': [64, 1200], 'payload_mode': 700}
        rng = random.Random(99)
        sizes = [payload_size(actor, rng) for _ in range(400)]
        self.assertGreater(len(set(sizes)), 150)
        for n in (64, 129, 333, 777, 1199, 1200):
            reply = dns_response(dns_query(17, n))
            self.assertEqual(DNS(reply).id, 17)
            self.assertEqual(sum(len(x) for x in DNS(reply).an[0].rdata), n)
            packet = IP(reflected_query('10.99.0.176', 17, n))
            self.assertEqual(packet[UDP].dport, 53)
            self.assertLess(28 + len(reply), 1500)
        with self.assertRaises(ValueError):
            dns_query(1, 1201)

    def test_linear_rates_and_missed_deadlines(self):
        actor = {'protocol': 'udp', 'ip': '10.99.0.60', 'seed': 7,
                 'rates': [0, 100], 'rate_interpolation': 'linear'}
        times = events(actor, 10)
        self.assertEqual(times, events(actor, 10))
        self.assertGreater(sum(t >= 5 for t in times), sum(t < 5 for t in times) * 2)
        self.assertEqual(mean_rate(actor), 50)
        log = io.StringIO()
        plan = {'start': 100, 'duration': 10}
        self.assertFalse(expired_event(actor, plan, 101, log, now=101.01))
        self.assertTrue(expired_event(actor, plan, 101, log, now=103))
        self.assertTrue(expired_event(actor, plan, 109.99, log, now=110.01))
        records = [json.loads(x) for x in log.getvalue().splitlines()]
        self.assertTrue(all(r['sent'] is False and r['error'] == 'generator_deadline_missed' for r in records))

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
            # Changing offline truth may change labels, never the observed model inputs.
            for actor in plan['actors']:
                actor['role'] = 'normal'
            (root / 'plan.json').write_text(json.dumps(plan))
            (root / 'attack-sent.jsonl').write_text('')
            with patch('extract_mlp_features.packets', return_value=iter(captured)):
                relabeled, _ = extract_episode(root)
            self.assertNotEqual([r['label'] for r in rows], [r['label'] for r in relabeled])
            for a, b in zip(rows, relabeled):
                for feature in ('syn_rate', 'handshake_completion', 'syn_retransmission_ratio'):
                    if math.isnan(a[feature]):
                        self.assertTrue(math.isnan(b[feature]))
                    else:
                        self.assertEqual(a[feature], b[feature])


if __name__ == '__main__':
    unittest.main()
