---
name: ark-paper-exp
description: >-
  Map paper claims to controlled experiments, enforce local GPU or 3-phase
  offline Docker guardrails, wrap runs in an immutable time/NaN harness, compute
  confidence intervals and significance tests, and maintain the experiment log
  bridge. Use when designing ablations, computing Wilson CIs or McNemar tests,
  or logging experimental results. Not for writing prose drafts or auditing
  LaTeX files.
when_to_use: >-
  Use when planning experiments, confirming local or Docker execution
  environments, wrapping runs with exp_harness.py, computing statistical
  CIs/tests, or writing experiment log bridges.
compatibility: "Windows, macOS, Linux; Python 3.10+ (stdlib only)"
metadata:
  author: dangtrannam
  version: "1.5.0"
---

# Paper Experiments & Statistical Analysis

Connect every paper claim to a controlled experiment, enforce leakage-free and network-isolated execution discipline, compute statistical uncertainty programmatically, and bridge raw outputs to drafting via `outputs/.drafts/<slug>-experiment-log.md`.

## Activation Boundary

- Use `ark-paper-exp` when mapping claims to experiments, gating local GPU or Docker runs, wrapping runs in `exp_harness.py`, computing Wilson CIs / McNemar / multi-seed statistics, or updating `outputs/.drafts/<slug>-experiment-log.md`.
- Hand off citation sweeps to `ark-paper-lit`, claim-to-`.tex` reconciliation to `ark-paper-audit`, and manuscript writing to `ark-paper-draft`.

## Workflow

1. **Map claims to structured conditions.** Before running code, enter each claim, domain-agnostic `Condition` (`role: reference | proposed | variant`, `varies_from`, `variation`), `MetricSpec` (`direction`, `unit`), reviewer objection neutralized, and artifact path into [experiment-log-template.md](./references/experiment-log-template.md). Isolate single training or inference knobs; enumerate every changed parameter for composite arms.
2. **Enforce environment confirmation & 3-Phase Docker Isolation.** Confirm the execution target (`local uv`, `Docker`, or `plan-only`) with the user first. For containerized runs, enforce 3 phases:
   - **Phase 0 (Deps):** build image / `uv sync` with network ON.
   - **Phase 1 (Data):** pre-fetch datasets and pretrained weights with network ON.
   - **Phase 2 (Exec):** run training and evaluation with `docker run --network none` so evaluation cannot silently pull external assets.
3. **Enforce leakage, harness, and reproducibility discipline.**
   - **Pre-GPU leakage and factor-bundling gate:** Before launching multi-seed training, verify (i) per-dataset split disjointness granularity (subject, room, camera, or sequence), (ii) zero hyperparameters carried over from a legacy or leaky validation split (otherwise replace with a pre-specified clean recipe or verify zero optimistic selection bias via strictly-nested inner-CV before claiming leakage-free training), and (iii) if a proposed method changes >=2 structural factors together, either schedule a factor-isolation ablation or explicitly restrict the claim to the composite arm.
   - Import immutable `[exp_harness.py](./scripts/exp_harness.py)` (`ExperimentHarness`, treated as a read-only trust boundary) to flush partial results at `stop_fraction * time_budget_sec`, abort cleanly on `NaN`/`Inf` divergence, and write atomic `results.json` + `hardware_profile.json` under `outputs/<slug>/runs/<run-id>/` (existing flat JSON directories remain valid).
   - Prefer invoking `compute_stats.py` via CLI or resolving `ark-paper-exp/scripts` dynamically (via environment variable or glob) rather than hardcoding a single relative plugin directory path inside project scripts.
   - Log sensitivity-matched operating points alongside fixed thresholds, save per-sample predictions on every split, benchmark both `1T` (`intra_op=1`) and multi-thread CPU latency alongside end-to-end preprocessing, disable OS background power throttling (e.g., Windows EcoQoS), and log negative ablations honestly.
4. **Compute uncertainty via `[compute_stats.py](./scripts/compute_stats.py)` and check the `PaperMode` Readiness Gate.** Apply Holm-Bonferroni across multi-pair tests and report `median` / `IQR` alongside `mean ± SD` on skewed seeds. If critical deficiencies remain (`MISSING_BASELINE`, `INSUFFICIENT_SEEDS`, `SYNTHETIC_DATA_FALLBACK`, `IDENTICAL_CONDITIONS`), downgrade `PaperMode` honestly (`FULL_PAPER` -> `PRELIMINARY_STUDY` / `NEGATIVE_RESULT` / `TECHNICAL_REPORT`) in `outputs/.drafts/<slug>-experiment-log.md`.

## Script Usage (`compute_stats.py` & `exp_harness.py`)

Pure Python 3 standard library; runs on Windows, macOS, and Linux (invoke `scripts/*.py` relative to this skill directory):
- Single Wilson interval: `scripts/compute_stats.py wilson 69 70 --confidence 0.95`
- Evaluation JSONs to CIs and `booktabs` LaTeX rows: `scripts/compute_stats.py from-eval eval_bench_a.json eval_bench_b.json --latex`
- Exact two-sided McNemar test / Holm-Bonferroni adjustment: `scripts/compute_stats.py mcnemar 12 1` / `scripts/compute_stats.py holm a=0.0107 b=0.0051`
- Multi-seed mean, SD, median, IQR, SEM, and 95% Student-t CI: `scripts/compute_stats.py multi-seed 94.1 94.8 93.9`
- Snapshot host hardware profile: `scripts/exp_harness.py hardware-profile --out-dir outputs/<slug>/runs/run-001`
- Importable read-only harness: `from exp_harness import ExperimentHarness` (`should_stop()`, `check_finite()`, `report_metric()`, `log_condition()`, `write_hardware_profile()`, `finalize()`)

## Definition of Done

- Every experiment maps to a claim and writes raw JSON results (`outputs/<slug>/runs/<run-id>/results.json` or project artifact path).
- Confidence intervals and significance tests come from `compute_stats.py` and match saved JSONs.
- `outputs/.drafts/<slug>-experiment-log.md` records all runs, negative ablations, `PaperMode` gate verdict, split granularity, and hardware specs with `verified` or `blocked` tags.
