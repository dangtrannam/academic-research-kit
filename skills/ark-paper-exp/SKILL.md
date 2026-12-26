---
name: ark-paper-exp
description: >-
  Map paper claims to controlled experiments, enforce local GPU or Docker
  replication guardrails, compute confidence intervals and significance tests,
  and maintain the per-paper experiment log bridge. Use when designing new
  ablations, computing Wilson CIs or McNemar tests, or logging experimental
  results. Not for writing prose drafts or auditing LaTeX files.
when_to_use: >-
  Use when planning experiments, confirming local/Docker execution environments,
  computing statistical CIs/tests, or writing experiment log bridges.
compatibility: "Windows, macOS, Linux; Python 3.10+ (stdlib only)"
metadata:
  author: dangtrannam
  version: "1.2.0"
---

# Paper Experiments & Statistical Analysis

Connect every paper claim to a controlled experiment, enforce leakage-free execution discipline, compute statistical uncertainty programmatically, and bridge raw outputs to drafting via `outputs/.drafts/<slug>-experiment-log.md`.

## Activation Boundary

- Use `ark-paper-exp` when mapping claims to experiments, gating local GPU or Docker runs, computing Wilson CIs / McNemar / multi-seed statistics, or updating `outputs/.drafts/<slug>-experiment-log.md`.
- Hand off citation sweeps to `ark-paper-lit`, claim-to-`.tex` reconciliation to `ark-paper-audit`, and manuscript writing to `ark-paper-draft`.

## Workflow

1. **Map claims to experiments.** Before running anything, enter each claim, the experiment that tests it, the reviewer objection it neutralizes, and its raw artifact path into [experiment-log-template.md](./references/experiment-log-template.md). Drop any experiment that serves no claim. Isolate both training and inference/post-processing factors (such as window stride vs. persistence gating) rather than changing multiple knobs at once; when running a composite arm, enumerate every changed parameter explicitly.
2. **Enforce the environment confirmation gate.** Never install packages or start training without confirming the execution target with the user (local GPU/CPU, isolated `uv` environment, or Docker) and verifying existing scripts and checkpoints remain untouched.
3. **Enforce leakage and reproducibility discipline.**
   - Verify and record split disjointness granularity per dataset (subject, room, camera, or sequence) rather than using a blanket label, and audit the validation-split provenance of any inherited HPO/Optuna hyperparameters before reusing them.
   - Pin random seeds, save raw outputs incrementally to new timestamped JSON files, and never overwrite prior checkpoints or evaluation logs.
   - For thresholded operational metrics (such as false positives per hour), evaluate sensitivity-matched operating points alongside fixed thresholds, and save per-sample predictions on every test, out-of-fold, and cross-dataset split so paired significance tests remain computable.
   - Record full benchmark hardware/runtime metadata (CPU/GPU SKU, RAM, OS, precision, single-thread `intra_op=1` alongside default multi-thread execution), include end-to-end feature-extraction latency alongside isolated classifier latency, and verify OS background power/QoS throttling (such as Windows EcoQoS or CPU governor scaling in headless subprocesses) is disabled or accounted for.
   - Record negative or failed ablations honestly alongside winning configurations.
4. **Compute uncertainty and significance via `[compute_stats.py](./scripts/compute_stats.py)`.** Never estimate confidence intervals or p-values manually. Apply step-down Holm-Bonferroni adjustment across multi-pair hypothesis families, and report `median` and `IQR` alongside `mean ± SD` when seed distributions are skewed by outliers.
5. **Write the `outputs/.drafts/<slug>-experiment-log.md` bridge.** Summarize verified metrics, artifact paths, figure inventory, negative results, and open questions using [experiment-log-template.md](./references/experiment-log-template.md) before handing off to `ark-paper-draft`.

## Script Usage (`compute_stats.py`)

Pure Python 3 standard library; runs on Windows, macOS, and Linux (invoke `scripts/compute_stats.py` relative to this skill directory):
- Single Wilson interval: `scripts/compute_stats.py wilson 69 70 --confidence 0.95`
- Evaluation JSONs to CIs and `booktabs` LaTeX rows: `scripts/compute_stats.py from-eval eval_bench_a.json eval_bench_b.json --latex`
- Exact two-sided McNemar test from discordant counts `(b, c)`: `scripts/compute_stats.py mcnemar 12 1`
- Multi-seed mean, SD, median, IQR, SEM, and 95% Student-t CI: `scripts/compute_stats.py multi-seed 94.1 94.8 93.9`
- Step-down Holm-Bonferroni p-value adjustment: `scripts/compute_stats.py holm M0_vs_M4=0.0107 TCN_vs_M4=0.0051 --alpha 0.05`
- Importable Python helpers: `wilson_interval(k, n, confidence=0.95)`, `mcnemar_exact(b, c)`, `multi_seed_stats(values)`, `holm_bonferroni(p_values, alpha=0.05)`, `parse_eval_json(data, source_name="", confidence=0.95)`

## Definition of Done

- Every experiment maps to a concrete claim and saves raw JSON results on disk.
- Confidence intervals and significance tests are generated by `compute_stats.py` and match the saved JSONs.
- `outputs/.drafts/<slug>-experiment-log.md` records all runs (including negative ablations), per-dataset split granularity, and hardware/runtime specs with explicit `verified` or `blocked` status tags.
