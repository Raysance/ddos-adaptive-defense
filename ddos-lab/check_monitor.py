"""Boundary tests for automatic blocking, using only in-memory access log lines."""
import json
import unittest
from auto_block import LIMIT, Monitor, WINDOW


class BlockingChecks(unittest.TestCase):
    def setUp(self):
        self.blocks = []
        self.watcher = Monitor(self.blocks.append)

    def log(self, n, stamp, ip='10.99.0.10'):
        line = json.dumps({'ip': ip, 'time': stamp})
        for _ in range(n):
            self.watcher.consume(line)

    def test_threshold_and_cooldown(self):
        self.assertEqual((LIMIT, WINDOW), (1000, 60))
        self.log(999, 5)
        self.log(1, 5, '10.99.0.11')
        self.assertEqual(self.blocks, [])
        self.log(1, 6)
        self.assertEqual(self.blocks, ['10.99.0.10'])
        self.log(1000, 65.99)
        self.assertEqual(len(self.blocks), 1)
        self.log(1000, 66)
        self.assertEqual(len(self.blocks), 2)

    def test_sliding_boundary(self):
        self.log(999, 10)
        self.log(1, 70)
        self.assertEqual(self.blocks, [])
        self.log(999, 70.1)
        self.assertEqual(self.blocks, ['10.99.0.10'])

    def test_invalid_and_outside(self):
        for line in ['x', 'null', '{}', '{"ip":"10.99.0.10","time":"NaN"}']:
            self.watcher.consume(line)
        for ip in ['10.99.0.0', '10.99.0.255', '192.0.2.1', '::1', 'bad']:
            self.log(LIMIT, 2, ip)
        self.assertEqual(self.blocks, [])


if __name__ == '__main__':
    unittest.main()
