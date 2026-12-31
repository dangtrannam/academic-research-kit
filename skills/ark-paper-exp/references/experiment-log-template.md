# Experiment Log & Replication Templates

Use these templates inside `ark-paper-exp` to bridge raw experiments and paper drafting.

## 1. Claims, Conditions & MetricSpec Contract

| Claim | Condition Name & Role (`reference` \| `proposed` \| `variant`) | `varies_from` & Single-Factor `variation` | Primary `MetricSpec` (`maximize` \| `minimize`, `unit`) | Reviewer Objection Neutralized | Artifact Path | Status |
|---|---|---|---|---|---|---|
| Learned model beats heuristic baseline at equal budget | `RuleBaseline` (`reference`) vs. `Proposed-M4` (`proposed`) | `varies_from: RuleBaseline`; `variation: learned graph backbone` | `f1_score` (`maximize`, `%`), `latency_ms` (`minimize`, `ms`) | "Why replace simple rules?" | `outputs/<slug>/runs/run-001/results.json` | `verified` |
| Gains are not split leakage | `RandomSplit-V1` (`variant`) | `varies_from: Proposed-M4`; `variation: window-level random split` | `balanced_accuracy` (`maximize`, `%`) | "Near-ceiling accuracy smells like leakage" | `outputs/<slug>/runs/run-002/results.json` | `pending` |

## 2. Experiment Readiness & `PaperMode` Honest-Downgrade Gate

Before handing off to `ark-paper-draft`, evaluate whether any deficiency trigger applies and lock `PaperMode` honestly:

| Deficiency Trigger | Condition | Required `PaperMode` Downgrade |
|---|---|---|
| *(none)* | Real benchmarks, named `reference` baselines, multi-seed/CI uncertainty, distinct conditions | `FULL_PAPER` |
| `INSUFFICIENT_SEEDS` or partial ablation matrix | Single seed on stochastic training or incomplete cross-dataset sweep | `PRELIMINARY_STUDY` |
| Proposed arm underperforms `reference` baseline | Hypothesis refuted under fair leakage-free evaluation | `NEGATIVE_RESULT` |
| `MISSING_BASELINE`, `SYNTHETIC_DATA_FALLBACK`, or `IDENTICAL_CONDITIONS` | No external baseline runnable, synthetic-only data, or two arms collapse to identical behavior | `TECHNICAL_REPORT` |

## 3. `outputs/.drafts/<slug>-experiment-log.md` Bridge Template

```markdown
# Experiment Log: <Paper Title / Slug>

- **PaperMode Verdict:** `FULL_PAPER` | `PRELIMINARY_STUDY` | `NEGATIVE_RESULT` | `TECHNICAL_REPORT` (triggers: `none` or list)

## One-Sentence Contribution
<The What / Why / So What in one sentence>

## Hardware & Environment
- **CPU / GPU SKU & VRAM:** e.g., Intel Core i7, NVIDIA RTX 4070 Ti SUPER (16 GB VRAM)
- **RAM & OS:** e.g., 32 GiB RAM, Windows 11 / Ubuntu 24.04
- **Runtime & Precision:** e.g., `uv` Python 3.12, Docker image digest, ONNX Runtime CPU FP32, thread configuration (`intra/inter_op_num_threads`)

## Experiments Run

### Experiment 1: <Name>
- **Claim tested:** <Which claim from table above>
- **Setup:** <Datasets, per-dataset split granularity, window size, seeds, hyperparameters>
- **Key result:** <Exact numbers + 95% CI from `compute_stats.py`>
- **Raw artifact(s):** `<path/to/result.json>`
- **Figures:** `<path/to/fig.pdf>`
- **Surprising / negative findings:** <Any unexpected failure modes>

## Negative & Failed Ablations (Honesty Log)
- `<config>`: <metric delta and why it did not help>

## Figure & Table Inventory
| Asset | Source Script / Artifact | Target Section |
|---|---|---|
| `table_cross_dataset` | `compute_stats.py from-eval ... --latex` | Results |
```

## 4. Local GPU / 3-Phase Docker Pre-Flight Checklist

- [ ] Confirm execution environment (`local uv`, `Docker`, or `plan-only`) before running code.
- [ ] For Docker runs, enforce **3-Phase Network Isolation**: Phase 0 (`uv sync` / image build, network ON) -> Phase 1 (dataset & checkpoint pre-fetch, network ON) -> Phase 2 (training & evaluation with `docker run --network none`).
- [ ] Wrap long or stochastic runs with immutable `exp_harness.py` (`ExperimentHarness`, never modified during tuning) to enforce `should_stop()` budget flushes, `check_finite()` NaN/Inf aborts, and atomic `results.json` + `hardware_profile.json` writes.
- [ ] Verify and document train/val/test split disjointness granularity per dataset (subject vs. room vs. camera vs. sequence — never a blanket label), plus split provenance of any inherited HPO/Optuna priors.
- [ ] Isolate both training and inference/post-processing ablation factors (e.g., stride vs. persistence gating), or enumerate every changed parameter explicitly for composite arms.
- [ ] For thresholded operational metrics (e.g., FP/h), log sensitivity-matched operating points alongside fixed thresholds, benchmark both `1T` (`intra_op=1`) and multi-thread CPU latency alongside end-to-end preprocessing, and confirm OS background power/QoS throttling (such as Windows EcoQoS) is disabled.
- [ ] Pin deterministic seed(s) and write outputs to a fresh path without overwriting existing checkpoints.
- [ ] Save full confusion matrices and per-sample predictions on every test/OOF/LODO split so Holm-adjusted McNemar tests, Wilson CIs, and multi-seed median/IQR summaries remain reproducible.
