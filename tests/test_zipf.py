"""Unit tests for the deterministic Zipf's Law statistical engine."""

import random
import unittest

from sec_zipf.zipf import (
    AlertLevel,
    AlertThresholds,
    analyze_zipf,
    chi_squared_p_value,
    zipf_probabilities,
)


class TestZipfEngine(unittest.TestCase):
    def test_zipf_probabilities_sum_to_one(self):
        probs = zipf_probabilities(9, s=1.0)
        self.assertEqual(len(probs), 9)
        self.assertAlmostEqual(sum(probs), 1.0, places=12)
        self.assertAlmostEqual(probs[0] / probs[1], 2.0, places=12)
        self.assertAlmostEqual(probs[0] / probs[8], 9.0, places=12)

    def test_exact_zipf_distribution_is_normal(self):
        probs = zipf_probabilities(9, s=1.0)
        nums = []
        for digit, p in enumerate(probs, start=1):
            count = int(round(p * 10_000))
            nums.extend([float(digit * 1000)] * count)
        report = analyze_zipf(nums)
        self.assertEqual(report.alert_level, AlertLevel.NORMAL)
        self.assertAlmostEqual(report.zipf_exponent, 1.0, places=2)
        self.assertGreater(report.r_squared, 0.999)
        self.assertLess(report.mad, 0.001)
        self.assertLess(report.ks_statistic, 0.002)
        self.assertEqual(report.spearman_rho, 1.0)
        self.assertLess(report.anomaly_score, 5.0)

    def test_log_uniform_financial_data_is_normal(self):
        rng = random.Random(12345)
        # Scale-invariant financial-like numbers spanning 5 orders of magnitude
        nums = [10 ** rng.uniform(2, 7) for _ in range(1500)]
        report = analyze_zipf(nums)
        self.assertEqual(report.alert_level, AlertLevel.NORMAL)
        self.assertGreater(report.r_squared, 0.94)
        self.assertLess(report.mad, 0.03)
        self.assertGreater(report.spearman_rho, 0.90)

    def test_uniform_random_triggers_alert(self):
        rng = random.Random(99)
        nums = [rng.uniform(1000, 1_000_000) for _ in range(1000)]
        report = analyze_zipf(nums)
        self.assertEqual(report.alert_level, AlertLevel.ALERT)
        self.assertGreater(report.anomaly_score, 65.0)
        self.assertLess(report.zipf_exponent, 0.50)
        self.assertTrue(len(report.alert_reasons) >= 2)

    def test_clustered_fabricated_numbers_trigger_alert(self):
        rng = random.Random(7)
        nums = [abs(rng.gauss(500_000, 40_000)) for _ in range(1000)]
        report = analyze_zipf(nums)
        self.assertEqual(report.alert_level, AlertLevel.ALERT)
        self.assertGreater(report.mad, 0.10)
        self.assertGreater(report.ks_statistic, 0.40)

    def test_custom_thresholds_respected(self):
        rng = random.Random(12345)
        nums = [10 ** rng.uniform(2, 7) for _ in range(1000)]
        strict = AlertThresholds(mad_alert=0.005)
        report = analyze_zipf(nums, thresholds=strict)
        self.assertEqual(report.alert_level, AlertLevel.ALERT)

    def test_small_sample_warning_emitted(self):
        nums = [100, 200, 300, 150, 250, 400, 500, 120, 180, 600]
        report = analyze_zipf(nums)
        self.assertTrue(any("Small sample size" in w for w in report.warnings))

    def test_empty_or_zero_raises(self):
        with self.assertRaises(ValueError):
            analyze_zipf([0.0, 0.0])

    def test_chi_squared_p_value_known_values(self):
        # df=8: chi2=15.507 -> p ~ 0.05; chi2=20.090 -> p ~ 0.01
        self.assertAlmostEqual(chi_squared_p_value(15.507, 8), 0.05, places=3)
        self.assertAlmostEqual(chi_squared_p_value(20.090, 8), 0.01, places=3)
        self.assertEqual(chi_squared_p_value(0.0, 8), 1.0)


if __name__ == "__main__":
    unittest.main()
