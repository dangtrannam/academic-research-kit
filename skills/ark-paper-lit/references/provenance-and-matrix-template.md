# Provenance Sidecar & Competitor Matrix Templates

Use these templates when recording literature coverage and head-to-head paper comparisons in `ark-paper-lit`.

## 1. Provenance Sidecar (`outputs/<slug>.provenance.md`)

```markdown
# Literature Provenance: <Topic / Paper Title>

- **Slug:** <slug>
- **Date:** YYYY-MM-DD
- **Verification Status:** PASS | PASS WITH NOTES | BLOCKED
- **Search Rounds Completed:** <N> (Saturation reached: yes/no)

## Queries Executed
| Round | Source | Query / Parameters | Hits | New Accepted | Status / Rate-Limit Notes |
|---|---|---|---|---|---|
| 1 | arXiv REST | `all:"graph neural network" AND all:benchmark` | 10 | 4 | verified |
| 2 | Semantic Scholar | citations of ... | 0 | 0 | blocked (HTTP 429) |

## Source Accounting
- **Consulted:** <count>
- **Accepted (claim-verified in text/abstract):** <list with IDs/DOIs>
- **Discovered only (`[CITATION NEEDED]` pending full-text check):** <list>
- **Rejected / Excluded (out of scope, withdrawn, or duplicate):** <list + reason>

## Gap Justification Boundary
State honestly whether the target research gap is `verified` across saturated rounds or `inferred` / `unverified` due to search blocks.
```

## 2. Competitor Comparison Matrix (`outputs/<slug>-lit-matrix.md`)

```markdown
# Competitor Source Comparison: <Topic>

| Paper / Method | Year & Venue | Input / Representation | Datasets Evaluated | Protocol (Group-Disjoint? Cross-Dataset?) | Reported Metrics | Deployment / Hardware | Caveats & Confidence |
|---|---|---|---|---|---|---|---|
| Prior Baseline | 2025 Conf | Feature vector + heuristic | Benchmark A (N=70) | Per-sample (within-set) | 82.86% Acc, 90% Rec, 75% Prec | CPU-only | `verified` (own prior work) |
| Competitor A | ... | ... | ... | ... | ... | ... | `verified` / `unverified` |
```

Rules:
- Distinguish **agreement**, **disagreement**, and **uncertainty** explicitly below the matrix.
- Never extrapolate missing hardware specs or unseen dataset splits; mark unstated details as `not reported`.
- End with a `Sources` section listing direct URLs, arXiv IDs (with version suffix), or DOIs.
