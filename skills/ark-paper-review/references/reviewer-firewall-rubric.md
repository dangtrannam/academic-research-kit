# Adversarial Reviewer Firewall Rubric

Use this rubric in `ark-paper-review` after `audit_latex.py` and `outputs/.drafts/<slug>-review-evidence.md` are ready.

## 1. Three-Reviewer Ensemble + Meta-Review

Default to calibrated skepticism: never give the benefit of the doubt when a claim lacks direct evidence.

| Role | Core Mandate | Primary Focus |
|---|---|---|
| **Reviewer 1: Methodologist & Leakage Hawk** | Attack internal validity | Data split disjointness, sample/group leakage, small-N uncertainty (Wilson CIs / multi-seed), ablation completeness, statistical significance |
| **Reviewer 2: Domain & Novelty Critic** | Attack positioning and contribution | "Off-the-shelf model = zero novelty", crowded prior art, self-overlap vs. prior papers, fair baselines |
| **Reviewer 3: Systems & Deployment Reviewer** | Attack practical claims | Real hardware measurements vs. estimates, model footprint/latency, edge failure modes, reproducibility of preprocessing/hyperparameters |
| **Optional Rebuttal Round** | Cross-examine reviewer claims | Reviewers challenge ungrounded or over-harsh critiques against `outputs/.drafts/<slug>-review-evidence.md` before meta-review |
| **Area Chair (Meta-Reviewer)** | Aggregate conservatively | Resolve disagreements by inspecting evidence notes; treat disputed weaknesses as serious until resolved |

## 2. 7-Dimension Readiness Scorecard

Score each dimension `1–10` with an explicit evidence link (`section/table/file`) so successive review iterations can be compared objectively (never emit ungrounded numbers):

| Dimension | Score (1-10) | Grounded Evidence & Remaining Gap |
|---|---|---|
| **1. Originality** | `<1-10>` | `<Positioning vs. lit-matrix.md and prior papers>` |
| **2. Rigor** | `<1-10>` | `<Split disjointness, CIs, Holm-adjusted tests, ablations>` |
| **3. Clarity** | `<1-10>` | `<Contribution framing, notation definitions, table symmetry>` |
| **4. Significance** | `<1-10>` | `<Practical or scientific impact of verified delta>` |
| **5. Reproducibility** | `<1-10>` | `<Hash-verified facts.json, hardware specs, code-vs-prose match>` |
| **6. Ethics & Limitations** | `<1-10>` | `<Honest threats to validity, negative results, venue section compliance>` |
| **7. Presentation** | `<1-10>` | `<audit_latex.py clean, tri-modal figure quality, page budget>` |

## 3. Empirical Systems & ML Rejection Traps Checklist

- [ ] **Architecture novelty trap:** Does the abstract/intro clearly frame *protocol + generalization + deployment* rather than implying an unmodified backbone is novel?
- [ ] **Ceiling accuracy trap:** Are near-100% scores on small benchmarks (e.g., N < 100 test units) defended immediately with group-disjoint splits, per-unit CIs, and leakage-gap ablations?
- [ ] **Generalization wording trap:** Does the paper distinguish *within-dataset cross-benchmark consistency* from *unseen zero-shot cross-dataset transfer*?
- [ ] **Self-overlap trap:** Is prior work cited clearly with zero verbatim reuse and a disjoint contribution unit?
- [ ] **Deployability trap:** Are runtime latency and model size measured empirically rather than asserted?
- [ ] **Factor-bundling and overclaiming trap:** Does any headline claim use `"proves"` without causal isolation or attribute gains to one factor when multiple hyperparameters or structural edits changed together?
- [ ] **Compiled metadata and author-order trap:** Does rendered PDF page 1 match intended author ordering (especially `IEEEtran` column-wise `\IEEEauthorblockN`), affiliation accuracy, biography/acknowledgment hygiene, and single/double-blind rules?

## 4. Required Output Shape (`outputs/<slug>-review.md`)

1. **Summary Assessment** (neutral 3-4 sentences + readiness rating)
2. **7-Dimension Readiness Scorecard** (1-10 per dimension with evidence links)
3. **Strengths** (evidence-backed)
4. **Critical Issues** (desk-reject or major-revision blockers)
5. **Major Issues** (weak baselines, unclear protocol, missing ablations)
6. **Minor Issues** (clarity, captions, notation, LaTeX lint)
7. **Reproducibility and Verification** (list `verified` vs `Verification: BLOCKED` checks explicitly)
8. **Inline Annotations** (tied to exact sections, tables, figures, and line numbers)
9. **Concrete Revision Plan** (ordered actions routed to `ark-paper-exp`, `ark-paper-audit`, or `ark-paper-draft`)
10. **Recommendation**
11. **Sources** (local files, scripts, URLs inspected)

## 5. Optional Post-Paper Lessons Capture (`outputs/<slug>-lessons.md`)

Once the manuscript converges to submission readiness, optionally record 3–7 durable lessons (venue formatting quirks, split-leakage traps caught, OS/runtime benchmark pitfalls, or `.bib` provenance gotchas) in `outputs/<slug>-lessons.md` so follow-up papers inherit institutional memory without polluting the manuscript directory.
