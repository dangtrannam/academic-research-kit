# research-kit

An in-repo Antigravity plugin bundling a structured, artifact-verified research paper workflow for `GAS_project` (designed for Paper 2 on ST-GCN fall detection and reusable across future papers).

## Structure

```text
.agents/plugins/research-kit/
├── plugin.json
├── README.md
├── rules/
│   └── AGENTS.md
└── skills/
    ├── paper-router/
    ├── paper-lit/       (+ scripts/fetch_bib.py)
    ├── paper-exp/       (+ scripts/compute_stats.py)
    ├── paper-audit/     (+ scripts/audit_claims.py)
    ├── paper-draft/     (+ references/venue-profiles.md, ieee-drafting-checklist.md)
    └── paper-review/    (+ scripts/audit_latex.py)
```

## Workflow Chain

```text
paper-router -> paper-lit -> paper-exp (+ extract-facts) -> paper-draft -> paper-audit -> paper-review
                                 ^                                             ^                |
                                 └─────────────────────────────────────────────┴── iterate ─────┘
```

1. **`paper-router`** — Classifies the current paper stage and hands off to the owning skill with active artifacts and `<slug>`.
2. **`paper-lit`** — Saturated literature search, programmatic BibTeX fetching/validation, competitor comparison matrix, and `.provenance.md` sidecar.
3. **`paper-exp`** — Claims-to-experiments contract, local GPU/Docker replication guardrails, Wilson CIs / McNemar / multi-seed stats, and `outputs/.drafts/<slug>-experiment-log.md`.
4. **`paper-draft`** — Narrative-first LaTeX drafting under pluggable venue profiles (`IEEEtran-conf`, `IEEEtran-journal`, `Springer`, `ML-conf`).
5. **`paper-audit`** — Deterministic extraction of ground-truth facts from JSON artifacts (feeding `paper-draft`), reconciliation against `.tex` claims, and post-edit verification.
6. **`paper-review`** — Venue-aware mechanical LaTeX scan plus 3-reviewer + Area Chair adversarial firewall separating blocked checks from genuine weaknesses.

## Paper 2 Quick Commands

Run from the repository root (`D:\FSB_Final_Capstone_Project\GAS_project`):

- **Fetch arXiv BibTeX or validate a `.bib` file (`paper-lit`):**
  ```powershell
  uv run python .agents/plugins/research-kit/skills/paper-lit/scripts/fetch_bib.py arxiv-bib 2503.06938v1
  uv run python .agents/plugins/research-kit/skills/paper-lit/scripts/fetch_bib.py check-bib thesis_report/Aegis_thesis_report/References/references.bib
  ```

- **Compute 95% Wilson CIs and LaTeX rows from Paper 2 evaluation JSONs (`paper-exp`):**
  ```powershell
  uv run python .agents/plugins/research-kit/skills/paper-exp/scripts/compute_stats.py from-eval fall-detection-training/evaluation_urfd_20251025_005451.json fall-detection-training/evaluation_GMDCSA24_20251025_011227.json fall-detection-training/evaluation_le2i_20251025_013051.json --latex
  ```

- **Extract facts and reconcile `.tex` numbers (`paper-audit`):**
  ```powershell
  uv run python .agents/plugins/research-kit/skills/paper-audit/scripts/audit_claims.py extract-facts fall-detection-training/evaluation_urfd_20251025_005451.json fall-detection-training/evaluation_GMDCSA24_20251025_011227.json fall-detection-training/evaluation_le2i_20251025_013051.json fall-detection-training/optuna_study_results.json fall-detection-training/enhanced_error_analysis_report.json --out outputs/paper2-facts.json
  uv run python .agents/plugins/research-kit/skills/paper-audit/scripts/audit_claims.py check-tex papers/paper2/main.tex --facts outputs/paper2-facts.json
  ```

- **Audit an IEEEtran manuscript without thesis false positives (`paper-review`):**
  ```powershell
  uv run python .agents/plugins/research-kit/skills/paper-review/scripts/audit_latex.py all thesis_report/IEEE_template/conference_101719.tex --venue ieee
  ```
