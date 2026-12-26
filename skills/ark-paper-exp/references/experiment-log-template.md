# Experiment Log & Replication Templates

Use these templates inside `ark-paper-exp` to bridge raw experiments and paper drafting.

## 1. Claims-to-Experiments Table

| Claim | Experiment / Ablation | Reviewer Objection Neutralized | Artifact Path | Status |
|---|---|---|---|---|
| Learned model beats heuristic baseline at equal budget | Heuristic vs. learned model head-to-head | "Why replace simple rules?" | `outputs/eval_bench_a.json` | `verified` |
| Gains are not split leakage | Random split vs. group-disjoint split | "Near-ceiling accuracy smells like leakage" | `outputs/leakage_ablation.json` | `pending` |

## 2. `outputs/.drafts/<slug>-experiment-log.md` Bridge Template

```markdown
# Experiment Log: <Paper Title / Slug>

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

## 3. Local GPU / Docker Pre-Flight Checklist

- [ ] Confirm execution environment (`local uv`, `Docker`, or `plan-only`) before running code.
- [ ] Verify and document train/val/test split disjointness granularity per dataset (subject vs. room vs. camera vs. sequence — never a blanket label), plus split provenance of any inherited HPO/Optuna priors.
- [ ] Isolate both training and inference/post-processing ablation factors (e.g., stride vs. persistence gating), or enumerate every changed parameter explicitly for composite arms.
- [ ] For thresholded operational metrics (e.g., FP/h), log sensitivity-matched operating points alongside fixed thresholds, benchmark both `1T` (`intra_op=1`) and multi-thread CPU latency alongside end-to-end preprocessing, and confirm OS background power/QoS throttling (such as Windows EcoQoS) is disabled.
- [ ] Pin deterministic seed(s) and write outputs to a fresh path without overwriting existing checkpoints.
- [ ] Save full confusion matrices and per-sample predictions on every test/OOF/LODO split so Holm-adjusted McNemar tests, Wilson CIs, and multi-seed median/IQR summaries remain reproducible.
