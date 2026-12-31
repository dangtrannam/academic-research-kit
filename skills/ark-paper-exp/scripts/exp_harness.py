#!/usr/bin/env python3
"""Immutable experiment execution harness: time-budget flush, NaN guard, and atomic JSON logging.

Pure Python 3.10+ standard library (Windows, macOS, Linux).
Treat this module as a read-only trust boundary during experiment tuning: import
`ExperimentHarness` into project training/evaluation scripts without modifying it.
"""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
import sys
import time

VALID_CONDITION_ROLES = frozenset({"reference", "proposed", "variant"})


def _configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def _normalize_scalar(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else float(value)


def _atomic_write_json(target_path, payload):
    target = Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    try:
        encoded = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False)
        tmp_path.write_text(encoded, encoding="utf-8")
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return target


class ExperimentHarness:
    """Deterministic time-budget, finiteness, and atomic artifact harness for research runs."""

    def __init__(
        self,
        output_dir,
        time_budget_sec=600.0,
        max_non_finite=5,
        stop_fraction=0.8,
        abort_on_nan=True,
        clock=None,
        quiet=False,
    ):
        if time_budget_sec <= 0:
            raise ValueError("time_budget_sec must be > 0")
        if not (0.0 < stop_fraction <= 1.0):
            raise ValueError("stop_fraction must be in (0.0, 1.0]")
        if max_non_finite < 1:
            raise ValueError("max_non_finite must be >= 1")

        self.output_dir = Path(output_dir)
        self.time_budget_sec = float(time_budget_sec)
        self.max_non_finite = int(max_non_finite)
        self.stop_fraction = float(stop_fraction)
        self.abort_on_nan = bool(abort_on_nan)
        self._clock = clock or time.monotonic
        self.quiet = bool(quiet)

        self._start_time = float(self._clock())
        self.metrics = {}
        self.conditions = {}
        self.steps_completed = 0
        self.nan_count = 0
        self.stopped_early = False
        self.aborted_non_finite = False

    def elapsed_sec(self):
        return max(0.0, float(self._clock()) - self._start_time)

    def step(self, count=1):
        self.steps_completed += int(count)
        return self.steps_completed

    def should_stop(self):
        """Return True once elapsed time reaches stop_fraction * time_budget_sec."""
        if self.elapsed_sec() >= self.stop_fraction * self.time_budget_sec:
            self.stopped_early = True
            return True
        return False

    def check_finite(self, value, name="metric"):
        """Validate finiteness of a numeric metric; flush and abort at max_non_finite."""
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"Metric '{name}' must be int or float, got {type(value).__name__}")
        fv = float(value)
        if math.isfinite(fv):
            return True

        self.nan_count += 1
        print(
            f"[WARN] ExperimentHarness: non-finite value ({value}) for '{name}' "
            f"({self.nan_count}/{self.max_non_finite})",
            file=sys.stderr,
        )
        if self.nan_count >= self.max_non_finite:
            self.aborted_non_finite = True
            self.stopped_early = True
            if self.abort_on_nan:
                self.finalize()
                raise RuntimeError(
                    f"Aborted after {self.nan_count} non-finite metric values (last: {name}={value})"
                )
        return False

    def report_metric(self, name, value, condition=None):
        """Record a finite scalar metric and print a standardized summary line."""
        metric_name = str(name).strip()
        if not metric_name:
            raise ValueError("Metric name must be non-empty")
        label = f"{condition}.{metric_name}" if condition else metric_name
        if not self.check_finite(value, label):
            return False

        stored = _normalize_scalar(value)
        if condition:
            cond_key = str(condition).strip()
            bucket = self.conditions.setdefault(
                cond_key,
                {"role": "proposed", "varies_from": "", "metrics": {}, "metadata": {}},
            )
            bucket["metrics"][metric_name] = stored
            if not self.quiet:
                print(f"SUMMARY condition={cond_key} metric={metric_name} value={stored}")
        else:
            self.metrics[metric_name] = stored
            if not self.quiet:
                print(f"{metric_name}: {stored}")
        return True

    def log_condition(self, name, metrics, role="proposed", varies_from="", metadata=None):
        """Record a structured experimental condition directly compatible with audit_claims.py."""
        cond_name = str(name).strip()
        if not cond_name:
            raise ValueError("Condition name must be non-empty")
        if role not in VALID_CONDITION_ROLES:
            raise ValueError(f"role must be one of {sorted(VALID_CONDITION_ROLES)}, got {role!r}")

        existing = self.conditions.get(cond_name, {})
        clean_metrics = dict(existing.get("metrics") or {})
        for k, v in (metrics or {}).items():
            mk = str(k).strip()
            if not mk:
                continue
            if self.check_finite(v, f"{cond_name}.{mk}"):
                stored = _normalize_scalar(v)
                clean_metrics[mk] = stored
                if not self.quiet:
                    print(f"SUMMARY condition={cond_name} metric={mk} value={stored}")

        merged_meta = dict(existing.get("metadata") or {})
        if isinstance(metadata, dict):
            merged_meta.update(metadata)

        record = {
            "role": role,
            "varies_from": str(varies_from or ""),
            "metrics": clean_metrics,
            "metadata": merged_meta,
        }
        self.conditions[cond_name] = record
        return record

    def write_hardware_profile(self, extra=None):
        """Write hardware_profile.json atomically into output_dir."""
        profile = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "os": platform.system(),
            "os_release": platform.release(),
            "os_version": platform.version(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "python_version": platform.python_version(),
            "cpu_count": os.cpu_count(),
        }
        if isinstance(extra, dict):
            profile["extra"] = extra
        return _atomic_write_json(self.output_dir / "hardware_profile.json", profile)

    def finalize(self):
        """Write results.json atomically into output_dir and return its Path."""
        payload = {
            "metrics": self.metrics,
            "conditions": self.conditions,
            "elapsed_sec": round(self.elapsed_sec(), 4),
            "time_budget_sec": self.time_budget_sec,
            "steps_completed": self.steps_completed,
            "nan_count": self.nan_count,
            "stopped_early": self.stopped_early,
            "aborted_non_finite": self.aborted_non_finite,
        }
        return _atomic_write_json(self.output_dir / "results.json", payload)


def build_parser():
    ap = argparse.ArgumentParser(description="Immutable experiment harness utilities.")
    sub = ap.add_subparsers(dest="command", required=True)

    p_hw = sub.add_parser("hardware-profile", help="Write hardware_profile.json into an output directory")
    p_hw.add_argument("--out-dir", required=True, help="Target run output directory")
    p_hw.add_argument("--json", action="store_true", help="Print profile JSON to stdout")
    return ap


def main(argv=None):
    _configure_stdio()
    args = build_parser().parse_args(argv)
    if args.command == "hardware-profile":
        harness = ExperimentHarness(args.out_dir, quiet=True)
        path = harness.write_hardware_profile()
        if args.json:
            print(path.read_text(encoding="utf-8"))
        else:
            print(f"Wrote hardware profile -> {path}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
