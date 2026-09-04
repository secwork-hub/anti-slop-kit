"""Tests for evals/statistical_analysis.py

Part of the phase-1 coverage push (ultra-plan 2026-09-04, W1.1).
Pure stdlib functions: confidence intervals, effect sizes, bootstrap,
condition summaries. Numbers are pinned so a formula change shows up.
Ported to unittest so scripts/check.sh collects it (issue #242).
"""

import contextlib
import importlib.util
import io
import math
import pathlib
import random
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(relpath, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# evals/ has no __init__.py; the dash-free name is a legal module name anyway.
sa = load("evals/statistical_analysis.py", "statistical_analysis")


class TestConfidenceInterval(unittest.TestCase):
    def test_empty_data_returns_zeros(self):
        self.assertEqual(sa.confidence_interval([]), (0.0, 0.0, 0.0))

    def test_single_value_degenerates_to_itself(self):
        self.assertEqual(sa.confidence_interval([7.5]), (7.5, 7.5, 7.5))

    def test_small_sample_uses_widened_z(self):
        data = [1.0, 2.0, 3.0, 4.0, 5.0]
        mean, lower, upper = sa.confidence_interval(data)
        # n=5 -> z = 2 + 2/5 = 2.4; stdev = sqrt(2.5); se = stdev/sqrt(5)
        se = math.sqrt(2.5) / math.sqrt(5)
        self.assertEqual(mean, 3.0)
        self.assertAlmostEqual(lower, 3.0 - 2.4 * se, places=12)
        self.assertAlmostEqual(upper, 3.0 + 2.4 * se, places=12)

    def test_large_sample_uses_normal_z(self):
        data = [float(i) for i in range(1, 33)]  # n = 32 > 30
        mean, lower, upper = sa.confidence_interval(data)
        se = (sum((x - 16.5) ** 2 for x in data) / 31) ** 0.5 / math.sqrt(32)
        self.assertEqual(mean, 16.5)
        self.assertAlmostEqual(lower, 16.5 - 1.96 * se, places=12)
        self.assertAlmostEqual(upper, 16.5 + 1.96 * se, places=12)
        self.assertLess(lower, mean)
        self.assertLess(mean, upper)


class TestCohensD(unittest.TestCase):
    def test_empty_group_returns_zero(self):
        self.assertEqual(sa.cohens_d([], [1.0, 2.0]), 0.0)
        self.assertEqual(sa.cohens_d([1.0, 2.0], []), 0.0)

    def test_single_element_group_returns_zero(self):
        self.assertEqual(sa.cohens_d([5.0], [1.0, 2.0, 3.0]), 0.0)
        self.assertEqual(sa.cohens_d([1.0, 2.0, 3.0], [5.0]), 0.0)

    def test_identical_groups_return_zero(self):
        self.assertEqual(sa.cohens_d([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]), 0.0)

    def test_known_effect_is_signed_and_exact(self):
        d = sa.cohens_d([1.0, 2.0, 3.0, 4.0, 5.0], [6.0, 7.0, 8.0, 9.0, 10.0])
        # pooled sd = sqrt(2.5); difference of means = -5
        self.assertAlmostEqual(d, -5.0 / math.sqrt(2.5), places=12)

    def test_zero_pooled_std_returns_zero(self):
        # Constant groups: no variance anywhere, no effect size.
        self.assertEqual(sa.cohens_d([4.0, 4.0, 4.0], [4.0, 4.0, 4.0]), 0.0)


class TestBootstrapConfidenceInterval(unittest.TestCase):
    def test_empty_data_returns_zeros(self):
        self.assertEqual(sa.bootstrap_confidence_interval([]), (0.0, 0.0, 0.0))

    def test_seeded_run_is_reproducible_and_bounded(self):
        random.seed(42)
        mean, lower, upper = sa.bootstrap_confidence_interval(
            [1.0, 2.0, 3.0, 4.0, 5.0], n_bootstrap=500
        )
        random.seed(42)
        mean2, lower2, upper2 = sa.bootstrap_confidence_interval(
            [1.0, 2.0, 3.0, 4.0, 5.0], n_bootstrap=500
        )
        self.assertEqual((mean, lower, upper), (mean2, lower2, upper2))
        self.assertEqual(mean, 3.0)
        # A bootstrap of resampled means stays inside the data range.
        self.assertGreaterEqual(lower, 1.0)
        self.assertLessEqual(upper, 5.0)
        self.assertLessEqual(lower, mean)
        self.assertGreaterEqual(upper, mean)


class TestAnalyzeCondition(unittest.TestCase):
    def test_empty_scores_report_zero_n_without_range(self):
        report = sa.analyze_condition([], "empty")
        self.assertEqual(report["condition"], "empty")
        self.assertEqual(report["n"], 0)
        self.assertEqual(report["mean"], 0.0)
        self.assertNotIn("min", report)
        self.assertNotIn("max", report)

    def test_single_score_has_zero_std(self):
        report = sa.analyze_condition([2.5], "one")
        self.assertEqual(report["n"], 1)
        self.assertEqual(report["mean"], 2.5)
        self.assertEqual(report["std"], 0.0)

    def test_normal_scores_carry_rounded_summary(self):
        report = sa.analyze_condition([1.0, 2.0, 3.0], "tri")
        self.assertEqual(report["n"], 3)
        self.assertAlmostEqual(report["mean"], 2.0, places=4)
        self.assertAlmostEqual(report["std"], 1.0, places=4)
        self.assertEqual(report["min"], 1.0)
        self.assertEqual(report["max"], 3.0)
        self.assertLess(report["ci_lower"], report["ci_upper"])


class TestCompareConditions(unittest.TestCase):
    BASE = [float(i) for i in range(10, 20)]  # sample sd = sqrt(8.25)

    def compare(self, shift):
        shifted = [x + shift for x in self.BASE]
        return sa.compare_conditions(self.BASE, shifted, "base", "shifted")

    def test_empty_groups_report_no_effect(self):
        report = sa.compare_conditions([], [1.0], "a", "b")
        self.assertEqual(report["effect_size"], "none")
        self.assertEqual(report["cohens_d"], 0.0)
        self.assertEqual(report["n1"], 0)

    def test_effect_size_tiers(self):
        sd = (8.25) ** 0.5
        cases = {
            0.1 * sd: "negligible",  # |d| ~ 0.1 < 0.2
            0.35 * sd: "small",  # 0.2 <= |d| ~ 0.35 < 0.5
            0.65 * sd: "medium",  # 0.5 <= |d| ~ 0.65 < 0.8
            1.4 * sd: "large",  # |d| ~ 1.4 >= 0.8
        }
        for shift, expected in cases.items():
            with self.subTest(shift=shift):
                report = self.compare(shift)
                self.assertEqual(report["effect_size"], expected)

    def test_report_fields(self):
        report = self.compare(2.0)
        self.assertEqual(report["comparison"], "base vs shifted")
        self.assertEqual(report["n1"], 10)
        self.assertEqual(report["n2"], 10)
        self.assertAlmostEqual(report["mean_diff"], -2.0, places=4)
        self.assertIn("cohens_d", report)


class TestPrintAnalysisReport(unittest.TestCase):
    def test_report_prints_conditions_and_comparisons(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            sa.print_analysis_report({"a": [1.0, 2.0, 3.0], "b": [4.0, 5.0, 6.0]})
        out = buf.getvalue()
        self.assertIn("STATISTICAL ANALYSIS REPORT", out)
        self.assertIn("a:", out)
        self.assertIn("b:", out)
        self.assertIn("a vs b:", out)
        self.assertIn("Cohen's d", out)


if __name__ == "__main__":
    unittest.main()
