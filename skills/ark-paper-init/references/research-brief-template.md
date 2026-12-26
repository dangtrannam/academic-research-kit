# Stage 0 Research Brief Template

Save initial discovery briefs to `outputs/.plans/<slug>.md` during `ark-paper-init`.

```markdown
# Research Brief: <Working Title>

- **Proposed Slug:** `<slug>`
- **Date:** YYYY-MM-DD
- **Target Venue Profile:** `IEEEtran-conf` | `IEEEtran-journal` | `Springer` | `ML-conf`
- **Discovery Status:** `verified` | `blocked` (note any arXiv/S2 rate limits)

## 1. Problem & Candidate Research Question
<2-4 sentences framing the problem, why current approaches fall short, and the specific question to investigate.>

## 2. Seed Papers & Citation Landscape
| Paper | ID / DOI | Year & Venue | Citations (Influential) | Role (Foundation / Baseline / Recent SOTA) | Notes |
|---|---|---|---|---|---|
| Author et al. | `arXiv:2402.03300v1` | 2024 Conf | 42 (7) | Recent SOTA | `verified` |

## 3. Tentative Research Gaps (Pending `ark-paper-lit` Saturation)
- **Gap 1 (`inferred`):** <Hypothesis to verify in formal literature review>
- **Gap 2 (`inferred`):** <Hypothesis to verify in formal literature review>

## 4. Candidate Datasets, Baselines & Constraints
- **Datasets:** <List candidate public benchmarks>
- **Baselines:** <Named methods to beat or compare against>
- **Compute / Deployment Constraints:** <Hardware budget, latency, or reproducibility constraints>

## 5. Handoff to `ark-paper-lit`
- **Seed queries:** `<query 1>`, `<query 2>`, `<query 3>`
- **Open questions to resolve first:** <Any scope or venue decisions>
```
