import unittest
from mlp.sweep_rule_thresholds import threshold_curve, compare_frontier, pareto_points


class SweepTests(unittest.TestCase):
    def test_complete_predictions_and_ties(self):
        curve = threshold_curve([1., 1., 2.], [0, 1, 1])
        self.assertEqual([(r['threshold'], r['tp'], r['fp']) for r in curve],
                         [(-1., 2, 1), (1., 1, 0), (2., 0, 0)])
        for threshold in (-2., 0., 1., 1.5, 2., 3.):
            outcomes = (sum(x > threshold and y == 1 for x, y in zip([1., 1., 2.], [0, 1, 1])),
                        sum(x > threshold and y == 0 for x, y in zip([1., 1., 2.], [0, 1, 1])))
            self.assertIn(outcomes, [(r['tp'], r['fp']) for r in curve])

    def test_frontier_and_equal_point_is_not_strictly_better(self):
        curve = threshold_curve([1., 1., 2.], [0, 1, 1])
        f = compare_frontier(curve, {'confusion_matrix': [[1, 0], [1, 1]]})
        self.assertEqual(f['rule_thresholds_strictly_dominating_mlp'], 0)
        self.assertEqual(f['min_rule_fpr_at_no_lower_recall']['fp'], 0)
        self.assertEqual(f['max_rule_recall_at_no_higher_fpr']['tp'], 1)
        f = compare_frontier(curve, {'confusion_matrix': [[0, 1], [1, 1]]})
        self.assertEqual(f['rule_thresholds_strictly_dominating_mlp'], 2)

    def test_pareto_removes_same_fp_lower_tp_and_same_tp_higher_fp(self):
        curve = threshold_curve([0., 1., 2., 3.], [0, 1, 0, 1])
        self.assertEqual([(r['fp'], r['tp']) for r in pareto_points(curve)], [(0, 1), (1, 2)])


if __name__ == '__main__':
    unittest.main()
