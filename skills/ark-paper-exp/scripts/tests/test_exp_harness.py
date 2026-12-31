import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

EXP_SCRIPTS = Path(__file__).resolve().parents[1]
AUDIT_SCRIPTS = Path(__file__).resolve().parents[3] / "ark-paper-audit" / "scripts"
sys.path.insert(0, str(EXP_SCRIPTS))
sys.path.insert(0, str(AUDIT_SCRIPTS))

import audit_claims  # noqa: E402
import exp_harness  # noqa: E402


class TestExpHarness(unittest.TestCase):
    def test_should_stop_uses_injectable_clock_and_stop_fraction(self):
        now = [100.0]
        with tempfile.TemporaryDirectory() as tmp:
            harness = exp_harness.ExperimentHarness(
                tmp,
                time_budget_sec=200.0,
                stop_fraction=0.8,
                clock=lambda: now[0],
                quiet=True,
            )
            self.assertFalse(harness.should_stop())
            now[0] = 259.9
            self.assertFalse(harness.should_stop())
            now[0] = 260.0  # elapsed = 160.0 == 0.8 * 200.0
            self.assertTrue(harness.should_stop())
            self.assertTrue(harness.stopped_early)

    def test_check_finite_rejects_nan_inf_and_flushes_on_abort(self):
        with tempfile.TemporaryDirectory() as tmp:
            harness = exp_harness.ExperimentHarness(
                tmp,
                max_non_finite=3,
                abort_on_nan=True,
                quiet=True,
            )
            harness.report_metric("val_loss", 0.412)
            harness.step(10)

            err_buf = io.StringIO()
            with redirect_stderr(err_buf):
                self.assertFalse(harness.report_metric("val_loss", float("nan")))
                self.assertFalse(harness.report_metric("val_loss", float("inf")))
                with self.assertRaises(RuntimeError):
                    harness.report_metric("val_loss", float("-inf"))

            self.assertEqual(harness.nan_count, 3)
            self.assertTrue(harness.aborted_non_finite)
            res_path = Path(tmp) / "results.json"
            self.assertTrue(res_path.is_file())
            saved = json.loads(res_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["metrics"]["val_loss"], 0.412)
            self.assertEqual(saved["steps_completed"], 10)
            self.assertEqual(saved["nan_count"], 3)
            self.assertTrue(saved["aborted_non_finite"])

    def test_log_condition_hardware_profile_and_audit_claims_compatibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp) / "runs" / "run-001"
            out_buf = io.StringIO()
            with redirect_stdout(out_buf):
                harness = exp_harness.ExperimentHarness(run_dir, time_budget_sec=300)
                harness.log_condition(
                    "Baseline-M0",
                    {"accuracy": 0.812, "latency_ms": 14.5},
                    role="reference",
                )
                harness.log_condition(
                    "ST-GCN-M4",
                    {"accuracy": 0.8731, "latency_ms": 12.42},
                    role="proposed",
                    varies_from="Baseline-M0",
                    metadata={"seed": 42},
                )
                harness.step(50)
                hw_path = harness.write_hardware_profile(extra={"device": "CPU-1T"})
                res_path = harness.finalize()

            self.assertIn("SUMMARY condition=ST-GCN-M4 metric=accuracy value=0.8731", out_buf.getvalue())
            self.assertTrue(hw_path.is_file())
            self.assertTrue(res_path.is_file())

            hw = json.loads(hw_path.read_text(encoding="utf-8"))
            self.assertIn("python_version", hw)
            self.assertEqual(hw["extra"]["device"], "CPU-1T")

            # Verify direct ingestion by audit_claims.py extract-facts
            facts_payload = audit_claims.extract_facts_from_files([str(res_path)])
            by_key = {f["key"]: f for f in facts_payload["facts"]}
            self.assertAlmostEqual(
                by_key["conditions.ST-GCN-M4.metrics.accuracy"]["pct"],
                87.31,
                places=2,
            )
            self.assertAlmostEqual(
                by_key["conditions.ST-GCN-M4.metrics.latency_ms"]["value"],
                12.42,
                places=2,
            )
            conds = audit_claims.extract_conditions_from_facts(facts_payload)
            self.assertIn("ST-GCN-M4", conds)
            self.assertIn("Baseline-M0", conds)

    def test_cli_hardware_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = exp_harness.main(["hardware-profile", "--out-dir", tmp, "--json"])
            self.assertEqual(rc, 0)
            parsed = json.loads(buf.getvalue())
            self.assertIn("os", parsed)
            self.assertTrue((Path(tmp) / "hardware_profile.json").is_file())

    def test_invalid_parameters_and_roles_raise(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                exp_harness.ExperimentHarness(tmp, time_budget_sec=0)
            with self.assertRaises(ValueError):
                exp_harness.ExperimentHarness(tmp, stop_fraction=1.5)
            with self.assertRaises(ValueError):
                exp_harness.ExperimentHarness(tmp, max_non_finite=0)
            harness = exp_harness.ExperimentHarness(tmp, quiet=True)
            with self.assertRaises(TypeError):
                harness.check_finite(True, "bad_bool")
            with self.assertRaises(ValueError):
                harness.log_condition("Arm-X", {"acc": 0.9}, role="invalid_role")

    def test_report_metric_with_condition_creates_bucket(self):
        with tempfile.TemporaryDirectory() as tmp:
            harness = exp_harness.ExperimentHarness(tmp, quiet=True)
            self.assertTrue(harness.report_metric("f1_score", 0.905, condition="Variant-B"))
            res_path = harness.finalize()
            saved = json.loads(res_path.read_text(encoding="utf-8"))
            self.assertAlmostEqual(saved["conditions"]["Variant-B"]["metrics"]["f1_score"], 0.905)

    def test_atomic_write_rejects_nan_in_metadata_and_cleans_up_tmp(self):
        with tempfile.TemporaryDirectory() as tmp:
            harness = exp_harness.ExperimentHarness(tmp, quiet=True)
            with self.assertRaises(ValueError):
                harness.write_hardware_profile(extra={"bad": float("nan")})
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
