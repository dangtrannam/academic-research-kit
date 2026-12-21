# Adversarial Reviewer Firewall Rubric

Use this rubric in `paper-review` after `audit_latex.py` and `outputs/.drafts/<slug>-review-evidence.md` are ready.

## 1. Three-Reviewer Ensemble + Meta-Review

Default to calibrated skepticism: never give the benefit of the doubt when a claim lacks direct evidence.

| Role | Core Mandate | Primary Focus |
|---|---|---|
| **Reviewer 1: Methodologist & Leakage Hawk** | Attack internal validity | Data split disjointness, frame/subject leakage, small-N uncertainty (Wilson CIs / multi-seed), ablation completeness, statistical significance |
| **Reviewer 2: Domain & Novelty Critic** | Attack positioning and contribution | "Off-the-shelf model = zero novelty", crowded prior art (2025 skeleton-fall papers), self-overlap vs prior papers, fair baselines |
| **Reviewer 3: Systems & Deployment Reviewer** | Attack practical claims | Real hardware measurements vs estimates, ONNX footprint/latency, edge failure modes, reproducibility of preprocessing/hyperparameters |
| **Area Chair (Meta-Reviewer)** | Aggregate conservatively | Resolve disagreements by inspecting evidence notes; treat disputed weaknesses as serious until resolved |

## 2. Applied Health-CV Rejection Traps Checklist

- [ ] **Architecture novelty trap:** Does the abstract/intro clearly frame *protocol + generalization + deployment* rather than implying an unmodified backbone is novel?
- [ ] **Ceiling accuracy trap:** Are near-100% scores on small datasets (e.g. URFD=70 videos) defended immediately with subject-disjoint splits, per-video CIs, and leakage-gap ablations?
- [ ] **Generalization wording trap:** Does the paper distinguish *within-dataset cross-benchmark consistency* from *unseen zero-shot cross-dataset transfer*?
- [ ] **Self-overlap trap:** Is prior work (e.g. Paper 1) cited clearly with zero verbatim reuse and a disjoint contribution unit?
- [ ] **Deployability trap:** Are edge latency and model size measured empirically rather than asserted?

## 3. Required Output Shape (`outputs/<slug>-review.md`)

1. **Summary Assessment** (neutral 3-4 sentences + readiness rating)
2. **Strengths** (evidence-backed)
3. **Critical Issues** (desk-reject or major-revision blockers)
4. **Major Issues** (weak baselines, unclear protocol, missing ablations)
5. **Minor Issues** (clarity, captions, notation, LaTeX lint)
6. **Reproducibility and Verification** (list `verified` vs `Verification: BLOCKED` checks explicitly)
7. **Inline Annotations** (tied to exact sections, tables, figures, and line numbers)
8. **Concrete Revision Plan** (ordered actions routed to `paper-exp`, `paper-audit`, or `paper-draft`)
9. **Recommendation**
10. **Sources** (local files, scripts, URLs inspected)
