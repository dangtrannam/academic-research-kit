import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import audit_claims  # noqa: E402


class TestAuditClaims(unittest.TestCase):
    def test_extract_facts_all_four_schemas(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            eval_p = root / "eval_urfd.json"
            opt_p = root / "optuna.json"
            err_p = root / "error.json"
            gen_p = root / "latency.json"

            eval_p.write_text(
                json.dumps(
                    {
                        "metadata": {"selected_dataset": "URFD", "window_size": 100},
                        "overall": {
                            "accuracy": 0.9857142857,
                            "precision": 0.9677419355,
                            "recall": 1.0,
                            "f1_score": 0.9836065574,
                            "confusion_matrix": [[39, 1], [0, 30]],
                            "total_samples": 70,
                        },
                    }
                ),
                encoding="utf-8",
            )
            opt_p.write_text(
                json.dumps(
                    {
                        "best_value": 0.8620689655,
                        "total_trials": 50,
                        "completed_trials": 26,
                        "best_params": {"batch_size": 64},
                    }
                ),
                encoding="utf-8",
            )
            err_p.write_text(
                json.dumps(
                    {
                        "summary": {"total_errors": 19, "false_positives": 10, "false_negatives": 9},
                        "category_breakdown": {"occlusion": 13, "low_lighting": 1},
                        "detailed_results": [
                            {"dataset": "URFD", "error_type": "FP"} for _ in range(1)
                        ]
                        + [{"dataset": "Le2i", "error_type": "FN"} for _ in range(18)],
                    }
                ),
                encoding="utf-8",
            )
            gen_p.write_text(
                json.dumps({"onnx_mb": 50.2, "timing": {"mean_ms": 14.5}}),
                encoding="utf-8",
            )

            payload = audit_claims.extract_facts_from_files([str(root)])
            by_key = {f["key"]: f for f in payload["facts"]}
            self.assertAlmostEqual(by_key["eval.URFD.accuracy"]["pct"], 98.57142857, places=4)
            self.assertAlmostEqual(by_key["optuna.best_value"]["pct"], 86.20689655, places=4)
            self.assertAlmostEqual(by_key["error.category.occlusion.pct"]["pct"], 68.42105, places=4)
            self.assertEqual(by_key["timing.mean_ms"]["value"], 14.5)

    def test_check_tex_matches_and_flags(self):
        facts = {
            "facts": [
                {"source": "eval_urfd.json", "category": "evaluation", "key": "eval.URFD.accuracy", "value": 0.985714, "pct": 98.5714}
            ]
        }
        tex = "\n".join(
            [
                r"% TODO: commented todo should be ignored",
                r"We reach 98.57\% (or 98.6\% rounded) on URFD.",
                r"Prior work reported 88.88\% [CITATION NEEDED].",
                r"Draft note: TBD.",
            ]
        )
        res = audit_claims.check_tex_against_facts(tex, facts, tolerance=0.15)
        self.assertEqual(len(res["matched"]), 2)
        self.assertEqual(len(res["unmatched"]), 1)
        self.assertEqual(res["unmatched"][0]["claimed_pct"], 88.88)
        self.assertEqual(len(res["errors"]), 2)
        markers = [e["marker"].upper() for e in res["errors"]]
        self.assertTrue(any("CITATION" in m for m in markers))
        self.assertIn("TBD", markers)

    def test_verify_edits(self):
        text = "Accuracy is 98.57% across 70 URFD clips."
        ok = audit_claims.verify_edits_in_text(
            text, absent_patterns=["TBD", "[CITATION NEEDED]"], present_patterns=["98.57%"]
        )
        self.assertTrue(ok["passed"])

        bad = audit_claims.verify_edits_in_text(
            text, absent_patterns=[r"\d+\.\d+%"], present_patterns=["missing_token"], use_regex=True
        )
        self.assertFalse(bad["passed"])
        self.assertEqual(len(bad["failures"]), 2)

    def test_extract_generic_facts_deep_nested_stats_and_proportions(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "stats_summary.json"
            p.write_text(
                json.dumps(
                    {
                        "exp2_cv3_oof": {
                            "arm_C": {
                                "accuracy": {
                                    "mean": 84.982,
                                    "std": 1.80,
                                    "ci95_lower": 82.75,
                                    "ci95_upper": 87.22,
                                },
                                "sensitivity": {"mean": 0.8653, "std": 0.0353},
                            }
                        },
                        "wilson": {
                            "accuracy": {"pct": 95.56, "lower_pct": 93.01, "upper_pct": 97.21},
                            "fall_rate": 0.3804,
                        },
                        "raw_runs": [{"accuracy": 0.99}],
                    }
                ),
                encoding="utf-8",
            )
            payload = audit_claims.extract_facts_from_files([str(p)])
            by_key = {f["key"]: f for f in payload["facts"]}
            self.assertAlmostEqual(by_key["exp2_cv3_oof.arm_C.accuracy.mean"]["pct"], 84.982, places=3)
            self.assertAlmostEqual(by_key["exp2_cv3_oof.arm_C.accuracy.std"]["pct"], 1.80, places=3)
            self.assertAlmostEqual(by_key["exp2_cv3_oof.arm_C.sensitivity.mean"]["pct"], 86.53, places=2)
            self.assertAlmostEqual(by_key["exp2_cv3_oof.arm_C.sensitivity.std"]["pct"], 3.53, places=2)
            self.assertAlmostEqual(by_key["wilson.accuracy.lower_pct"]["pct"], 93.01, places=2)
            self.assertNotIn("pct", by_key["wilson.fall_rate"])
            self.assertFalse(any(k.startswith("raw_runs") for k in by_key))

    def test_check_tex_default_tolerance_rejects_near_miss_collisions(self):
        facts = {
            "facts": [
                {"source": "err.json", "category": "error_analysis", "key": "error.low_lighting.pct", "value": 1, "pct": 5.26},
                {"source": "exp4.json", "category": "generic", "key": "fp_reduction_pct", "value": 38.04, "pct": 38.04},
                {"source": "stats.json", "category": "generic", "key": "acc.mean", "value": 84.982, "pct": 84.982},
            ]
        }
        tex = "\n".join(
            [
                r"SD was 5.16\% and old claim was 38.1\%.",
                r"Fixed claims: 38.0\% and 84.98\%.",
            ]
        )
        res = audit_claims.check_tex_against_facts(tex, facts)
        matched_vals = sorted(m["claimed_pct"] for m in res["matched"])
        unmatched_vals = sorted(u["claimed_pct"] for u in res["unmatched"])
        self.assertEqual(matched_vals, [38.0, 84.98])
        self.assertEqual(unmatched_vals, [5.16, 38.1])

    def test_role_separation_prevents_bound_and_spread_saturation(self):
        facts = {
            "facts": [
                {
                    "source": "stats.json",
                    "category": "generic",
                    "key": "exp3.M4.f1_score.mean",
                    "role": "primary",
                    "value": 82.03,
                    "pct": 82.03,
                },
                {
                    "source": "stats.json",
                    "category": "generic",
                    "key": "exp2.M4.URFD.f1_score.ci95_lower",
                    "role": "bound",
                    "value": 82.03,
                    "pct": 82.03,
                },
                {
                    "source": "stats.json",
                    "category": "generic",
                    "key": "exp3.posetcn.balanced_accuracy.std",
                    "role": "spread",
                    "value": 7.40,
                    "pct": 7.40,
                },
                {
                    "source": "stats.json",
                    "category": "generic",
                    "key": "exp1.urfd.accuracy.lower_pct",
                    "role": "bound",
                    "value": 72.38,
                    "pct": 72.38,
                },
                {
                    "source": "stats.json",
                    "category": "generic",
                    "key": "exp1.urfd.accuracy.upper_pct",
                    "role": "bound",
                    "value": 89.91,
                    "pct": 89.91,
                },
            ]
        }
        tex = "\n".join(
            [
                r"Macro F1 reached 82.03\% with persistence drop 7.4\%.",
                r"Dispersion was 88.07$\pm$7.40\% and CI [72.38\%, 89.91\%].",
            ]
        )
        res = audit_claims.check_tex_against_facts(tex, facts)
        # Standalone 82.03% prefers primary over bound; standalone 7.4% does NOT collide with std
        self.assertEqual([u["claimed_pct"] for u in res["unmatched"]], [7.4])
        by_line_val = {(m["line"], m["claimed_pct"]): m["matches"][0] for m in res["matched"]}
        self.assertEqual(by_line_val[(1, 82.03)]["key"], "exp3.M4.f1_score.mean")
        self.assertEqual(by_line_val[(2, 7.40)]["role"], "spread")
        self.assertEqual(by_line_val[(2, 72.38)]["role"], "bound")
        self.assertEqual(by_line_val[(2, 89.91)]["role"], "bound")

        # Opt-in --include-bounds restores permissive matching while keeping primary ranked first
        res_all = audit_claims.check_tex_against_facts(tex, facts, include_bounds=True)
        self.assertEqual(res_all["unmatched"], [])
        self.assertEqual(res_all["matched"][0]["matches"][0]["key"], "exp3.M4.f1_score.mean")


if __name__ == "__main__":
    unittest.main()
