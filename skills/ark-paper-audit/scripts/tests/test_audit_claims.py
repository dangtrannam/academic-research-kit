import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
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

    def test_source_hashes_and_verify_hashes_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            res_json = root / "run1.json"
            res_json.write_text(json.dumps({"latency_ms": 12.4}), encoding="utf-8")
            facts_file = root / "facts.json"

            with redirect_stdout(io.StringIO()):
                rc = audit_claims.main(["extract-facts", str(res_json), "--out", str(facts_file)])
            self.assertEqual(rc, 0)
            payload = json.loads(facts_file.read_text(encoding="utf-8"))
            self.assertIn(str(res_json), payload["source_hashes"])

            # Intact
            buf_ok = io.StringIO()
            with redirect_stdout(buf_ok):
                rc_ok = audit_claims.main(["verify-hashes", str(facts_file), "--json"])
            self.assertEqual(rc_ok, 0)
            self.assertTrue(json.loads(buf_ok.getvalue())["passed"])

            # Modified source file
            res_json.write_text(json.dumps({"latency_ms": 99.9}), encoding="utf-8")
            buf_mod = io.StringIO()
            with redirect_stdout(buf_mod):
                rc_mod = audit_claims.main(["verify-hashes", str(facts_file), "--json"])
            self.assertEqual(rc_mod, 1)
            rep_mod = json.loads(buf_mod.getvalue())
            self.assertEqual(len(rep_mod["modified"]), 1)

            # Missing source file
            res_json.unlink()
            buf_miss = io.StringIO()
            with redirect_stdout(buf_miss):
                rc_miss = audit_claims.main(["verify-hashes", str(facts_file), "--json"])
            self.assertEqual(rc_miss, 1)
            rep_miss = json.loads(buf_miss.getvalue())
            self.assertEqual(len(rep_miss["missing"]), 1)

    def test_csv_ingestion_emits_role_tagged_facts_and_proportions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csv_p = root / "bench_summary.csv"
            csv_p.write_text(
                "condition,accuracy,f1_score,latency_ms,std\n"
                "ST-GCN-M4,0.8731,0.8610,12.42,0.018\n"
                "PoseTCN,0.8120,0.7990,8.15,0.025\n",
                encoding="utf-8",
            )
            payload = audit_claims.extract_facts_from_files([str(root)])
            by_key = {f["key"]: f for f in payload["facts"]}
            self.assertAlmostEqual(by_key["csv.bench_summary.ST-GCN-M4.accuracy"]["pct"], 87.31, places=2)
            self.assertAlmostEqual(by_key["csv.bench_summary.ST-GCN-M4.latency_ms"]["value"], 12.42, places=2)
            self.assertEqual(by_key["csv.bench_summary.ST-GCN-M4.std"]["role"], "spread")
            self.assertIn("ST-GCN-M4", audit_claims.extract_conditions_from_facts(payload))

    def test_strict_section_scalars_and_condition_whitelist(self):
        facts = {
            "facts": [
                {"source": "bench.csv", "category": "csv", "key": "csv.bench.ST-GCN-M4.f1_score", "role": "primary", "value": 0.873, "pct": 87.3},
                {"source": "bench.csv", "category": "csv", "key": "csv.bench.ST-GCN-M4.latency_ms", "role": "primary", "value": 12.42},
                {"source": "bench.csv", "category": "csv", "key": "csv.bench.Baseline-M0.f1_score", "role": "primary", "value": 0.812, "pct": 81.2},
                {"source": "bench.csv", "category": "csv", "key": "csv.bench.Baseline-M0.latency_ms", "role": "primary", "value": 14.50},
            ]
        }
        tex = "\n".join(
            [
                r"\section{Introduction}",
                r"Prior edge deployments targeted 33.3 ms budgets in 2024 across 3 cameras.",
                r"\section{Experimental Results}",
                r"As shown in Fig. 4 and Section 3.2, batch size 64 at $p < 0.05$ achieves 12.4 ms latency.",
                r"However, an unverified claim of 4.85 ms appears here.",
                r"\begin{table}[t]",
                r"\begin{tabular}{lcc}",
                r"Condition & F1 & Latency (ms) \\",
                r"\textbf{Baseline-M0} & 0.812 & 14.5 \\",
                r"\textbf{ST-GCN-M4} & 0.873 & 12.4 \\",
                r"Phantom-Ablation-Z & 0.873 & 12.4 \\",
                r"\end{tabular}",
                r"\end{table}",
            ]
        )
        # Default mode leaves scalar/condition checks off (zero regression)
        res_default = audit_claims.check_tex_against_facts(tex, facts)
        self.assertNotIn("unmatched_scalars", res_default)

        # Strict scalar + condition check
        res_strict = audit_claims.check_tex_against_facts(
            tex,
            facts,
            check_scalars=True,
            conditions=["Baseline-M0", "ST-GCN-M4"],
        )
        # 33.3 ms in Introduction is lenient -> exempted; Fig. 4, Section 3.2, 64, 0.05 -> allowlisted/masked
        # Only 4.85 in Experimental Results is flagged!
        unmatched_vals = [u["claimed_scalar"] for u in res_strict["unmatched_scalars"]]
        self.assertEqual(unmatched_vals, [4.85])

        # Fabricated condition Phantom-Ablation-Z is flagged, while header & known rows pass
        bad_conds = [c["condition"] for c in res_strict["unknown_conditions"]]
        self.assertEqual(bad_conds, ["Phantom-Ablation-Z"])

    def test_markdown_table_strict_section_scalars_and_conditions(self):
        facts = {
            "facts": [
                {"source": "b.csv", "category": "csv", "key": "csv.b.Arm-A.f1_score", "role": "primary", "value": 0.912},
            ]
        }
        md = "\n".join(
            [
                "## Related Work",
                "Prior systems needed 45.6 ms.",
                "## Results",
                "| Condition | F1 |",
                "|---|---|",
                "| Arm-A | 0.912 |",
                "| Ghost-Arm | 0.777 |",
            ]
        )
        rep = audit_claims.check_tex_against_facts(md, facts, check_scalars=True, conditions=["Arm-A"])
        self.assertEqual([u["claimed_scalar"] for u in rep["unmatched_scalars"]], [0.777])
        self.assertEqual([c["condition"] for c in rep["unknown_conditions"]], ["Ghost-Arm"])

    def test_check_tex_cli_scalars_and_conditions_from_facts_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            csv_p = root / "runs.csv"
            csv_p.write_text("condition,latency_ms\nModelA,11.2\n", encoding="utf-8")
            facts_p = root / "facts.json"
            with redirect_stdout(io.StringIO()):
                audit_claims.main(["extract-facts", str(csv_p), "--out", str(facts_p)])

            clean_tex = root / "clean.tex"
            clean_tex.write_text(
                "\\section{Results}\n\\begin{tabular}{lc}\nModelA & 11.2 \\\\\n\\end{tabular}\n",
                encoding="utf-8",
            )
            bad_tex = root / "bad.tex"
            bad_tex.write_text(
                "\\section{Results}\n\\begin{tabular}{lc}\nFakeModel & 99.4 \\\\\n\\end{tabular}\n",
                encoding="utf-8",
            )
            with redirect_stdout(io.StringIO()):
                rc_clean = audit_claims.main(
                    ["check-tex", str(clean_tex), "--facts", str(facts_p), "--check-scalars", "--conditions-from-facts", "--json"]
                )
                rc_bad = audit_claims.main(
                    ["check-tex", str(bad_tex), "--facts", str(facts_p), "--check-scalars", "--conditions-from-facts", "--json"]
                )
            self.assertEqual(rc_clean, 0)
            self.assertEqual(rc_bad, 1)

    def test_verify_hashes_legacy_payload_without_hashes(self):
        rep = audit_claims.verify_fact_hashes({"generated_from": ["old.json"], "facts": []})
        self.assertFalse(rep["has_hashes"])
        self.assertFalse(rep["passed"])
        self.assertIn("warning", rep)

    def test_real_latex_en_dashes_thousands_lenient_tables_and_escaped_amp(self):
        facts = {
            "facts": [
                {"source": "s.json", "category": "generic", "key": "conditions.Ryu & Jung.metrics.f1", "role": "primary", "value": 0.912},
                {"source": "s.json", "category": "generic", "key": "conditions.Ryu & Jung.metrics.f1_hi", "role": "bound", "value": 0.962},
                {"source": "s.json", "category": "generic", "key": "dataset.total_windows", "role": "primary", "value": 113391},
            ]
        }
        tex = "\n".join(
            [
                r"\section{Related Work}",
                r"\begin{table}\begin{tabular}{lc}",
                r"ExternalStudy2024 & 0.745 \\",
                r"\end{tabular}\end{table}",
                r"\section{Experimental Setup}",
                r"Evaluated on GMDCSA-24 under Windows build 26300 with lr $1.5 \times 10^{-4}$.",
                r"\section{Results}",
                r"Across 113,391 windows, F1 ranged 0.912--0.962---8 frames per clip.",
                r"\begin{table}\begin{tabular}{lcc}",
                r"\textbf{Protocol / Split} & \textbf{Acc. (\%)} & \textbf{95\% CI} \\",
                r"Ryu \& Jung & 0.912 & 0.962 \\",
                r"\end{tabular}\end{table}",
            ]
        )
        conds = audit_claims.extract_conditions_from_facts(facts)
        self.assertEqual(conds, ["Ryu & Jung"])
        rep = audit_claims.check_tex_against_facts(tex, facts, check_scalars=True, conditions=conds)
        self.assertEqual(rep["unmatched_scalars"], [])
        self.assertEqual(rep["unknown_conditions"], [])

    def test_verify_fact_hashes_cross_platform_backslash_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sub = root / "sub"
            sub.mkdir()
            f = sub / "m.json"
            f.write_text("{}", encoding="utf-8")
            digest = audit_claims._sha256_file(f)
            rep = audit_claims.verify_fact_hashes({"source_hashes": {r"sub\m.json": digest}}, base_dir=root)
            self.assertTrue(rep["passed"])

    def test_check_tex_tags_unmatched_pct_zones_and_strict_sections_only(self):
        facts = {
            "facts": [
                {"source": "eval.json", "category": "evaluation", "key": "eval.cv3.accuracy", "value": 0.8859, "pct": 88.59}
            ]
        }
        tex = "\n".join(
            [
                r"\section{Related Work}",
                r"Prior work reported 98.18\% accuracy on a 70/30 split.",
                r"\section{Results}",
                r"Our model reaches 88.59\% accuracy, beating a phantom 77.77\% figure.",
            ]
        )
        rep_all = audit_claims.check_tex_against_facts(tex, facts, tolerance=0.05)
        self.assertEqual(len(rep_all["matched"]), 1)
        self.assertEqual(rep_all["matched"][0]["zone"], "strict")
        by_val = {u["claimed_pct"]: u["zone"] for u in rep_all["unmatched"]}
        self.assertEqual(by_val, {98.18: "lenient", 77.77: "strict"})

        rep_strict = audit_claims.check_tex_against_facts(
            tex, facts, tolerance=0.05, strict_sections_only=True
        )
        self.assertEqual(len(rep_strict["matched"]), 1)
        self.assertEqual([u["claimed_pct"] for u in rep_strict["unmatched"]], [77.77])


if __name__ == "__main__":
    unittest.main()
