# Experiment Log & Replication Templates

Use these templates inside `paper-exp` to bridge raw experiments and paper drafting.

## 1. Claims-to-Experiments Table

| Claim | Experiment / Ablation | Reviewer Objection Neutralized | Artifact Path | Status |
|---|---|---|---|---|
| Learned detector beats rule baseline at equal budget | V1-rule vs V2-STGCN head-to-head | "Why replace rules?" | `evaluation_urfd_*.json` | `verified` |
| Gains are not frame leakage | Random split vs subject-independent split | "98%+ smells like leakage" | `outputs/leakage_ablation.json` | `pending` |

## 2. `experiment_log.md` Bridge Template

```markdown
# Experiment Log: <Paper Title / Slug>

## One-Sentence Contribution
<The What / Why / So What in one sentence>

## Hardware & Environment
- **Host / GPU:** e.g., NVIDIA RTX 4070 Ti Super (16 GB VRAM), CPU Intel i7
- **Runtime:** e.g., `uv` Python 3.12 / Docker image digest / ONNX Runtime CPU

## Experiments Run

### Experiment 1: <Name>
- **Claim tested:** <Which claim from table above>
- **Setup:** <Datasets, split rule, window size, seeds, hyperparameters>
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
- [ ] Verify train/val/test split script enforces subject/series disjointness (no adjacent frames across splits).
- [ ] Pin deterministic seed(s) and write outputs to a fresh path without overwriting existing checkpoints.
- [ ] Save full confusion matrices and per-sample error files so McNemar and Wilson CIs remain reproducible.
