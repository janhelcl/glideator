import unittest

from ground_crew import paired


class PairedIntervalTests(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(paired.BOOTSTRAP_RESAMPLES, 5000)
        self.assertEqual(paired.CONFIDENCE, 0.95)
        self.assertIsInstance(paired.SEED, int)

    def test_pairing_is_candidate_minus_baseline(self):
        improvement, lower, upper = paired.paired_interval([1.0], [0.25], ["CZ"])
        self.assertAlmostEqual(improvement, -0.75)
        self.assertAlmostEqual(lower, -0.75)
        self.assertAlmostEqual(upper, -0.75)

    def test_point_estimate_weights_sites_equally(self):
        # Three CZ wins of +1 and one DE loss of -1 pool to +0.5; weighting
        # countries equally would instead give 0.
        improvement, lower, upper = paired.paired_interval(
            [0.0, 0.0, 0.0, 1.0], [1.0, 1.0, 1.0, 0.0], ["CZ", "CZ", "CZ", "DE"]
        )
        self.assertAlmostEqual(improvement, 0.5)
        # Stratified resampling keeps both country counts, so every
        # resample repeats +0.5.
        self.assertAlmostEqual(lower, 0.5)
        self.assertAlmostEqual(upper, 0.5)

    def test_stratified_resampling_preserves_country_counts(self):
        # The lone DE difference of +100 must appear in every resample, so the
        # interval collapses; a bootstrap ignoring strata would vary.
        improvement, lower, upper = paired.paired_interval(
            [1.0, 2.0, 1.0], [1.0, 2.0, 101.0], ["CZ", "CZ", "DE"]
        )
        self.assertAlmostEqual(improvement, 100 / 3)
        self.assertAlmostEqual(lower, 100 / 3)
        self.assertAlmostEqual(upper, 100 / 3)

    def test_interval_brackets_point_estimate(self):
        improvement, lower, upper = paired.paired_interval(
            [0.1, 0.9, 0.2, 0.8], [0.4, 0.7, 0.5, 0.9], ["CZ", "CZ", "DE", "DE"]
        )
        self.assertAlmostEqual(improvement, 0.125)
        self.assertLess(lower, upper)
        self.assertLessEqual(lower, improvement)
        self.assertLessEqual(improvement, upper)

    def test_result_is_repeatable(self):
        args = ([0.2, 0.9, 0.1, 0.4], [0.5, 0.8, 0.3, 0.9], ["CZ", "DE", "CZ", "DE"])
        self.assertEqual(len(paired.paired_interval(*args)), 3)
        self.assertEqual(paired.paired_interval(*args), paired.paired_interval(*args))

    def test_accepts_any_sequences_and_ints(self):
        improvement, lower, upper = paired.paired_interval((0, 1), (1, 2), ("CZ", "DE"))
        self.assertAlmostEqual(improvement, 1.0)
        self.assertAlmostEqual(lower, 1.0)
        self.assertAlmostEqual(upper, 1.0)

    def test_rejects_empty_inputs(self):
        cases = [
            ([], [], []),
            ([], [1.0], ["CZ"]),
            ([1.0], [], ["CZ"]),
            ([1.0], [1.0], []),
        ]
        for args in cases:
            with self.subTest(args=args), self.assertRaises(ValueError):
                paired.paired_interval(*args)

    def test_rejects_length_mismatch(self):
        cases = [
            ([1.0, 2.0], [1.0], ["CZ", "DE"]),
            ([1.0], [1.0], ["CZ", "DE"]),
            ([1.0, 2.0], [1.0, 2.0], ["CZ"]),
        ]
        for args in cases:
            with self.subTest(args=args), self.assertRaises(ValueError):
                paired.paired_interval(*args)

    def test_rejects_invalid_scores(self):
        for bad in ("1.0", None, True, [1.0], float("nan"), float("inf"), -float("inf")):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    paired.paired_interval([bad], [0.0], ["CZ"])
                with self.assertRaises(ValueError):
                    paired.paired_interval([0.0], [bad], ["CZ"])

    def test_rejects_invalid_countries(self):
        for bad in (1, None, "", "  "):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                paired.paired_interval([0.0], [1.0], [bad])

    def test_rejects_strings_and_non_sequences(self):
        with self.assertRaises(ValueError):
            paired.paired_interval(1.0, [1.0], ["CZ"])
        with self.assertRaises(ValueError):
            paired.paired_interval([1.0, 2.0], [2.0, 3.0], "CZ")
        with self.assertRaises(ValueError):
            paired.paired_interval("ab", "cd", ["CZ", "DE"])
