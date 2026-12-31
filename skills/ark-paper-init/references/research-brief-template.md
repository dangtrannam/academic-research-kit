# Stage 0 Research Brief Template

Save initial discovery briefs to `outputs/.plans/<slug>.md` during `ark-paper-init`.

```markdown
# Research Brief: <Working Title>

- **Proposed Slug:** `<slug>`
- **Date:** YYYY-MM-DD
- **Target Venue Profile:** `IEEEtran-conf` | `IEEEtran-journal` | `Springer` | `ML-conf`
- **Discovery Status:** `verified` | `blocked` (note any arXiv/OpenAlex/S2 rate limits)
- **Novelty Pre-Screen (`inferred`):** `go` | `differentiate` | `high-overlap` (`novelty_score=<0..1>`, formal saturation pending `ark-paper-lit`)

## 1. Problem & Candidate Research Question
<2-4 sentences framing the problem, why current approaches fall short, and the specific question to investigate.>

## 2. Best-of-3 Candidate Contribution Framings
| Option | One-Sentence Contribution Angle | Novelty (1-5) | Feasibility (1-5) | Evidence Fit (1-5) | Verdict |
|---|---|---|---|---|---|
| A | <Protocol / empirical rigor framing> | 4 | 5 | 5 | **Selected** |
| B | <Architectural / algorithmic variant framing> | 3 | 3 | 3 | Rejected (<reason>) |
| C | <Systems / deployment trade-off framing> | 4 | 4 | 3 | Backup / merged |

## 3. Seed Papers & Citation Landscape
| Paper | ID / DOI | Year & Venue | Citations (Influential) | Role (Foundation / Baseline / Recent SOTA) | Notes |
|---|---|---|---|---|---|
| Author et al. | `arXiv:2402.03300v1` | 2024 Conf | 42 (7) | Recent SOTA | `verified` |

## 4. Tentative Research Gaps (Pending `ark-paper-lit` Saturation)
- **Gap 1 (`inferred`):** <Hypothesis to verify in formal literature review>
- **Gap 2 (`inferred`):** <Hypothesis to verify in formal literature review>

## 5. Candidate Datasets, Baselines & Constraints
- **Datasets:** <List candidate public benchmarks>
- **Baselines:** <Named methods to beat or compare against>
- **Compute / Deployment Constraints:** <Hardware budget, latency, or reproducibility constraints>

## 6. Handoff to `ark-paper-lit`
- **Seed queries:** `<query 1>`, `<query 2>`, `<query 3>`
- **Open questions to resolve first:** <Any scope or venue decisions>
```
