import unittest
from mlp.sweep_mlp_thresholds import risk_curve, align_predictions, compare_envelopes
from mlp.sweep_rule_thresholds import point


class MLPThresholdTests(unittest.TestCase):
    def test_tied_scores_and_saturated_endpoints(self):
        scores, labels = [0., .5, .5, 1.], [0, 0, 1, 1]
        curve = risk_curve(scores, labels)
        for r in curve:
            self.assertEqual(r['tp'], sum(s >= r['threshold'] and y == 1 for s, y in zip(scores, labels)))
            self.assertEqual(r['fp'], sum(s >= r['threshold'] and y == 0 for s, y in zip(scores, labels)))
        self.assertEqual((curve[0]['tp'], curve[0]['fp']), (2, 2))
        self.assertEqual((curve[-1]['tp'], curve[-1]['fp']), (0, 0))

    def test_prediction_alignment_rejects_mislabeled_or_duplicate_rows(self):
        row = dict(protocol='http', episode='a', ip='10.0.0.1', window_end='5', label='1')
        pred = dict(row, risk='.8', prediction='1')
        self.assertEqual(align_predictions([row], [pred]), [.8])
        with self.assertRaises(ValueError):
            align_predictions([row], [dict(pred, label='0')])
        with self.assertRaises(ValueError):
            align_predictions([row], [pred, pred])

    def test_crossing_frontiers_are_reported(self):
        rule = [point(1, 2, 0, 4, 3), point(0, 4, 3, 4, 3)]
        mlp = [point(1, 1, 0, 4, 3), point(.5, 3, 1, 4, 3), point(0, 4, 3, 4, 3)]
        budgets, intervals = compare_envelopes(rule, mlp, 4, 3)
        self.assertEqual([r['outcome'] for r in budgets], ['rule_better', 'mlp_better', 'mlp_better', 'equal'])
        self.assertEqual(intervals[0]['fpr_to_exclusive'], 1/3)
        self.assertTrue(intervals[-1]['includes_one'])


if __name__ == '__main__':
    unittest.main()
