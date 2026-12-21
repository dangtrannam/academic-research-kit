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


if __name__ == "__main__":
    unittest.main()
