import unittest

from ground_crew.judge_metrics import score


class JudgeMetricsTests(unittest.TestCase):
    def test_counts_confusion_and_ratios(self):
        rows = [
            {"expected": True, "actual": True, "seconds": 2.0},
            {"expected": True, "actual": False, "seconds": 4.0},
            {"expected": False, "actual": True, "seconds": 6.0},
            {"expected": False, "actual": False, "seconds": 8.0},
        ]
        self.assertEqual(
            score(rows),
            {
                "tp": 1,
                "tn": 1,
                "fp": 1,
                "fn": 1,
                "errors": 0,
                "total": 4,
                "precision": 0.5,
                "recall": 0.5,
                "accuracy": 0.5,
                "mean_seconds": 5.0,
            },
        )

    def test_errors_reduce_accuracy_and_missed_positives_reduce_recall(self):
        rows = [
            {"expected": True, "actual": None, "seconds": 1.0},
            {"expected": False, "actual": None, "seconds": 3.0},
            {"expected": True, "actual": True, "seconds": 2.0},
        ]
        result = score(rows)
        self.assertEqual(result["errors"], 2)
        self.assertAlmostEqual(result["accuracy"], 1 / 3)
        self.assertAlmostEqual(result["recall"], 0.5)
        self.assertEqual(result["precision"], 1.0)
        self.assertEqual(result["mean_seconds"], 2.0)

    def test_undefined_ratios_are_none(self):
        self.assertEqual(
            score([]),
            {
                "tp": 0,
                "tn": 0,
                "fp": 0,
                "fn": 0,
                "errors": 0,
                "total": 0,
                "precision": None,
                "recall": None,
                "accuracy": None,
                "mean_seconds": None,
            },
        )
        result = score([{"expected": False, "actual": None, "seconds": 1.0}])
        self.assertIsNone(result["precision"])
        self.assertIsNone(result["recall"])
        self.assertEqual(result["accuracy"], 0.0)

    def test_invalid_judgments_are_rejected(self):
        with self.assertRaises(ValueError):
            score([{"expected": 1, "actual": True, "seconds": 1.0}])
        with self.assertRaises(ValueError):
            score([{"expected": True, "actual": "yes", "seconds": 1.0}])


if __name__ == "__main__":
    unittest.main()