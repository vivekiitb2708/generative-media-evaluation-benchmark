import unittest
from validate_batch import score


class ValidationTests(unittest.TestCase):
    def test_confusion(self):
        rows = [dict(key=str(i), verdict=v) for i, v in
                enumerate(["PASS", "REVIEW", "FAIL", "PASS", "ERROR"])]
        result = score({"schema": "fidelity-batch/1", "rows": rows},
                       dict(zip("01234", ["defect", "defect", "ok", "ok", "defect"])))
        self.assertEqual(result["cases"]["missed"], ["0"])
        self.assertEqual(result["cases"]["unscored"], ["4"])
        self.assertEqual(result["coverage"], .8)
        self.assertIsNone(result["inconclusive_rate"])
        self.assertEqual(result["scored_recall"], .5)
        self.assertEqual(result["scored_false_alarm_rate"], .5)

    def test_new_results_replace_old_verdicts(self):
        rows = [dict(id="a", verdict="REVIEW", result="INCONCLUSIVE"),
                dict(id="b", verdict="FAIL", result="REVIEW"),
                dict(id="c", verdict="PASS", result="NO CHANGE FOUND")]
        result = score({"schema": "fidelity/1", "rows": rows}, dict(a="defect", b="defect", c="ok"))
        self.assertEqual(result["cases"]["unscored"], ["a"])
        self.assertEqual(result["scored_recall"], 1)
        self.assertAlmostEqual(result["inconclusive_rate"], 1/3)
        with self.assertRaises(ValueError):
            score({"schema": "fidelity/1", "rows": [dict(id="a", verdict="PASS", result="GOOD")]}, {"a": "ok"})

    def test_labels(self):
        report = dict(schema="fidelity-batch/1", rows=[dict(key="x", verdict="PASS")])
        with self.assertRaises(ValueError):
            score(report, {})
        self.assertIsNone(score(report, {"x": "ok"})["scored_recall"])
