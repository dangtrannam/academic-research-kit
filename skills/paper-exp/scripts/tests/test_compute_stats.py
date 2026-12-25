import contextlib
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import compute_stats  # noqa: E402


class TestComputeStats(unittest.TestCase):
    def test_wilson_interval_urfd_and_edges(self):
        res = compute_stats.wilson_interval(69, 70, confidence=0.95)
        self.assertAlmostEqual(res["pct"], 98.57142857, places=5)
        self.assertGreater(res["lower_pct"], 92.0)
        self.assertLess(res["lower_pct"], 93.0)
        self.assertGreater(res["upper_pct"], 99.6)
        self.assertLessEqual(res["upper_pct"], 100.0)

        zero_res = compute_stats.wilson_interval(0, 20)
        self.assertEqual(zero_res["lower"], 0.0)
        full_res = compute_stats.wilson_interval(20, 20)
        self.assertAlmostEqual(full_res["upper"], 1.0, places=9)

        with self.assertRaises(ValueError):
            compute_stats.wilson_interval(0, 0)

    def test_mcnemar_exact(self):
        res = compute_stats.mcnemar_exact(12, 1)
        self.assertAlmostEqual(res["p_value"], 2.0 * (1 + 13) / 8192.0, places=10)
        self.assertEqual(res["method"], "exact-binomial")

        tied = compute_stats.mcnemar_exact(5, 5)
        self.assertEqual(tied["p_value"], 1.0)
        empty = compute_stats.mcnemar_exact(0, 0)
        self.assertEqual(empty["p_value"], 1.0)

    def test_multi_seed_stats(self):
        res = compute_stats.multi_seed_stats([94.0, 95.0, 96.0])
        self.assertEqual(res["n"], 3)
        self.assertEqual(res["df"], 2)
        self.assertAlmostEqual(res["mean"], 95.0, places=6)
        self.assertAlmostEqual(res["std"], 1.0, places=6)
        self.assertAlmostEqual(res["median"], 95.0, places=6)
        self.assertAlmostEqual(res["iqr"], 1.0, places=6)
        self.assertEqual(res["min"], 94.0)
        self.assertEqual(res["max"], 96.0)
        self.assertLess(res["ci95_lower"], 95.0)
        self.assertGreater(res["ci95_upper"], 95.0)

        skewed = compute_stats.multi_seed_stats([82.30, 88.20, 88.20, 90.49, 91.15])
        self.assertAlmostEqual(skewed["median"], 88.20, places=6)
        self.assertAlmostEqual(skewed["iqr"], 2.29, places=2)

    def test_holm_bonferroni_step_down_and_cli(self):
        pairs = [
            ("M2_vs_M4", 9.35e-8),
            ("TCN_vs_M4", 0.0051),
            ("M4D_vs_M4", 1.0),
            ("M0_vs_M5", 0.0009),
        ]
        res = compute_stats.holm_bonferroni(pairs, alpha=0.05)
        self.assertEqual([r["label"] for r in res], ["M2_vs_M4", "TCN_vs_M4", "M4D_vs_M4", "M0_vs_M5"])
        by_lbl = {r["label"]: r for r in res}
        self.assertEqual(by_lbl["M2_vs_M4"]["rank"], 1)
        self.assertEqual(by_lbl["M2_vs_M4"]["multiplier"], 4)
        self.assertTrue(by_lbl["M2_vs_M4"]["reject"])
        self.assertEqual(by_lbl["M0_vs_M5"]["rank"], 2)
        self.assertEqual(by_lbl["M0_vs_M5"]["multiplier"], 3)
        self.assertAlmostEqual(by_lbl["M0_vs_M5"]["p_holm"], 0.0027, places=6)
        self.assertEqual(by_lbl["TCN_vs_M4"]["rank"], 3)
        self.assertEqual(by_lbl["TCN_vs_M4"]["multiplier"], 2)
        self.assertAlmostEqual(by_lbl["TCN_vs_M4"]["p_holm"], 0.0102, places=6)
        self.assertEqual(by_lbl["M4D_vs_M4"]["p_holm"], 1.0)
        self.assertFalse(by_lbl["M4D_vs_M4"]["reject"])

        # Step-down monotonicity check: rank-2 adjusted p cannot fall below rank-1 adjusted p
        mono = compute_stats.holm_bonferroni([0.02, 0.021, 0.50])
        self.assertAlmostEqual(mono[0]["p_holm"], 0.06, places=6)
        self.assertAlmostEqual(mono[1]["p_holm"], 0.06, places=6)

        with self.assertRaises(ValueError):
            compute_stats.holm_bonferroni([])
        with self.assertRaises(ValueError):
            compute_stats.holm_bonferroni([1.2])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(compute_stats.main(["holm", "a=0.01", "b=0.20", "--json"]), 0)

    def test_parse_eval_json_and_latex(self):
        fixture = {
            "metadata": {"selected_dataset": "URFD"},
            "overall": {
                "accuracy": 69.0 / 70.0,
                "confusion_matrix": [[39, 1], [0, 30]],
            },
        }
        parsed = compute_stats.parse_eval_json(fixture, source_name="urfd.json")
        self.assertEqual(parsed["dataset"], "URFD")
        self.assertEqual(parsed["n"], 70)
        self.assertAlmostEqual(parsed["precision"]["pct"], 96.77419, places=4)
        self.assertAlmostEqual(parsed["recall"]["pct"], 100.0, places=6)
        self.assertEqual(parsed["warnings"], [])

        rows = compute_stats.format_eval_latex_rows([parsed])
        self.assertEqual(len(rows), 1)
        self.assertIn("URFD & 70 & 98.57 [", rows[0])
        self.assertTrue(rows[0].endswith(r"\\"))


if __name__ == "__main__":
    unittest.main()
