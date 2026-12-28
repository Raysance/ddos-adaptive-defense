"""Check calibration isolation and quantile boundaries."""
import unittest
from mlp.naive_rules import calibrate_normal_p95, predict_rule


class NaiveRuleTests(unittest.TestCase):
    def normal_rows(self):
        return [dict(protocol='http', split='train', label='0', request_rate=str(n))
                for n in range(1, 101)]

    def test_calibration_ignores_attack_validation_test_and_other_protocol(self):
        rows = self.normal_rows()
        original = calibrate_normal_p95(rows, 'http')
        extra = [dict(protocol='http', split=split, label=label, request_rate='1000000')
                 for split, label in [('train', '1'), ('validation', '0'), ('test', '0')]]
        extra.append(dict(protocol='udp', split='train', label='0', byte_rate='1000000'))
        self.assertEqual(original, calibrate_normal_p95(rows + extra, 'http'))
        self.assertEqual(original['threshold'], 95)

    def test_threshold_ties_are_normal(self):
        rule = calibrate_normal_p95(self.normal_rows(), 'http')
        self.assertEqual(predict_rule([{'request_rate': '95'}, {'request_rate': '95.1'}], rule), [0, 1])

    def test_missing_normal_calibration_fails(self):
        with self.assertRaises(ValueError):
            calibrate_normal_p95([], 'http')


if __name__ == '__main__':
    unittest.main()
