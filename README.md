# academic-research-kit

An artifact-verified academic paper production plugin for AI coding agents (Antigravity and Claude Code). It enforces early-stage OpenAlex/arXiv/Semantic Scholar discovery and novelty pre-screening, live 3-layer citation verification, leakage-free and network-isolated experiment execution, SHA-256 hash-verified claim-to-JSON/CSV auditing, venue-aware LaTeX drafting, and an adversarial multi-reviewer firewall—powered by six zero-dependency Python 3.10+ standard-library scripts and zero external LLM API keys.

## Repository Structure

```text
academic-research-kit/
├── plugin.json                     # Antigravity plugin manifest
├── .claude-plugin/plugin.json      # Claude Code plugin manifest
├── rules/
│   └── AGENTS.md                   # Cross-skill invariants (provenance, traceability, venue separation)
└── skills/
    ├── ark-paper-router/           # Stage classifier, Co-Pilot modes, and artifact handoff
    ├── ark-paper-init/             # Stage 0 discovery + scripts/discover_papers.py (OpenAlex + arXiv + S2 + novelty)
    ├── ark-paper-lit/              # Saturated lit search + scripts/fetch_bib.py (offline check-bib + live verify-bib)
    ├── ark-paper-exp/              # Experiment contracts + scripts/compute_stats.py + scripts/exp_harness.py
    ├── ark-paper-audit/            # SHA-256 & JSON/CSV fact auditing + scripts/audit_claims.py
    ├── ark-paper-draft/            # Venue-profiled LaTeX drafting + tri-modal figure audit checklist
    └── ark-paper-review/           # Mechanical LaTeX audit + scripts/audit_latex.py + 7D reviewer firewall
```

## Workflow Chain & Co-Pilot Collaboration Modes

```text
ark-paper-router -> [ark-paper-init] -> ark-paper-lit -> ark-paper-exp (+ extract-facts) -> ark-paper-draft -> ark-paper-audit -> ark-paper-review
                                                              ^                                                      ^                   |
                                                              └──────────────────────────────────────────────────────┴──── iterate ──────┘
```

Runs natively on Claude Code and Antigravity subscriptions under three collaboration modes:
- **`co-pilot` (default):** Pause for human confirmation at Stage 0 scope lock, experiment environment pre-flight, and pre-submission review triage.
- **`gate-only`:** Advance while deterministic CLI gates pass; pause only on critical blockers (`BLOCKED` APIs, audit failures, or `PaperMode` downgrade).
- **`step-by-step`:** Confirm every individual stage handoff.

1. **`ark-paper-router`** — Classifies the current paper stage, selects collaboration mode, and hands off to the single owning skill with active artifacts and `<slug>`.
2. **`ark-paper-init`** — Stage 0 research discovery: scans OpenAlex (10,000 req/day free) and arXiv, runs a heuristic Stage-0 `novelty` pre-screen, inspects Semantic Scholar citation graphs/authors, compares Best-of-3 contribution framings, and writes `outputs/.plans/<slug>.md`.
3. **`ark-paper-lit`** — Saturated literature search, programmatic arXiv/CrossRef/DOI BibTeX fetching, offline `check-bib` syntax validation, live 3-layer `verify-bib` metadata verification (`VERIFIED` / `SUSPICIOUS` / `HALLUCINATED` / `BLOCKED`), competitor matrix, and `.provenance.md` sidecar.
4. **`ark-paper-exp`** — Claims/conditions contract, 3-phase `--network none` Docker isolation, immutable `exp_harness.py` (`ExperimentHarness` time-budget flush, NaN abort, atomic `results.json` + `hardware_profile.json`), `PaperMode` honest-downgrade gate, Wilson CIs / McNemar / multi-seed / Holm-Bonferroni stats, and `outputs/.drafts/<slug>-experiment-log.md`.
5. **`ark-paper-draft`** — Narrative-first LaTeX drafting under pluggable venue profiles (`IEEEtran-conf`, `IEEEtran-journal`, `Springer`, `ML-conf`) with a tri-modal figure audit checklist.
6. **`ark-paper-audit`** — Deterministic extraction of role-tagged ground-truth facts and SHA-256 `source_hashes` from JSON and CSV artifacts, `verify-hashes` drift detection, percentage and strict-section `--check-scalars` / `--conditions` reconciliation, and post-edit verification on disk.
7. **`ark-paper-review`** — Venue-aware mechanical LaTeX scan (`hygiene`, `assets`, `sections`, `latex-syntax`, `citations`, `logs`, `overlap`) plus a 3-reviewer + optional Rebuttal Round + Area Chair firewall and 7-Dimension Readiness Scorecard.

## Installation

### As a Git Submodule (Antigravity / In-Repo Plugin)

```bash
git submodule add https://github.com/dangtrannam/academic-research-kit.git .agents/plugins/academic-research-kit
```

### Claude Code Plugin

Install directly from GitHub or add as a local plugin directory:

```bash
claude --plugin-dir /path/to/academic-research-kit
```

## Quick Commands

All six scripts require only **Python 3.10+** (pure standard library, tested on Linux, macOS, and Windows). Run them from your project root (adjusting `<plugin-dir>` to where this repo is installed, e.g., `.agents/plugins/academic-research-kit`):

- **Discover seed papers, pre-screen novelty, and inspect citation graphs (`ark-paper-init`):**
  ```bash
  python <plugin-dir>/skills/ark-paper-init/scripts/discover_papers.py openalex "graph neural network benchmark" --year-min 2023 --sort citations
  python <plugin-dir>/skills/ark-paper-init/scripts/discover_papers.py novelty "Subject-disjoint ST-GCN fall detection benchmark" --source both
  python <plugin-dir>/skills/ark-paper-init/scripts/discover_papers.py arxiv "graph neural network" --category cs.LG --sort date --max 10
  python <plugin-dir>/skills/ark-paper-init/scripts/discover_papers.py s2-paper arXiv:2402.03300
  ```

- **Fetch arXiv/DOI BibTeX, validate syntax offline, and verify live metadata (`ark-paper-lit`):**
  ```bash
  python <plugin-dir>/skills/ark-paper-lit/scripts/fetch_bib.py arxiv-bib 2503.06938v1
  python <plugin-dir>/skills/ark-paper-lit/scripts/fetch_bib.py doi 10.1109/ACCESS.2021.3058219
  python <plugin-dir>/skills/ark-paper-lit/scripts/fetch_bib.py check-bib papers/<slug>/references.bib
  python <plugin-dir>/skills/ark-paper-lit/scripts/fetch_bib.py verify-bib papers/<slug>/references.bib --fail-on-hallucinated
  ```

- **Compute CIs/significance tests and snapshot experiment hardware (`ark-paper-exp`):**
  ```bash
  python <plugin-dir>/skills/ark-paper-exp/scripts/compute_stats.py wilson 69 70 --confidence 0.95
  python <plugin-dir>/skills/ark-paper-exp/scripts/compute_stats.py from-eval eval_bench_a.json eval_bench_b.json --latex
  python <plugin-dir>/skills/ark-paper-exp/scripts/compute_stats.py holm M0_vs_M4=0.0107 TCN_vs_M4=0.0051
  python <plugin-dir>/skills/ark-paper-exp/scripts/exp_harness.py hardware-profile --out-dir outputs/<slug>/runs/run-001
  ```

- **Extract hash-tracked JSON/CSV facts and audit `.tex` percentages, scalars, and conditions (`ark-paper-audit`):**
  ```bash
  python <plugin-dir>/skills/ark-paper-audit/scripts/audit_claims.py extract-facts outputs/results --out outputs/<slug>-facts.json
  python <plugin-dir>/skills/ark-paper-audit/scripts/audit_claims.py verify-hashes outputs/<slug>-facts.json
  python <plugin-dir>/skills/ark-paper-audit/scripts/audit_claims.py check-tex papers/<slug>/main.tex --facts outputs/<slug>-facts.json --check-scalars --conditions-from-facts
  ```

- **Audit LaTeX hygiene, figure assets, sections, syntax, citations, and self-overlap (`ark-paper-review`):**
  ```bash
  python <plugin-dir>/skills/ark-paper-review/scripts/audit_latex.py all papers/<slug>/main.tex --venue ieee --max-pages 8 --against papers/<prior-slug>/main.tex --fail-on-error
  python <plugin-dir>/skills/ark-paper-review/scripts/audit_latex.py hygiene papers/<slug>/main.tex --fail-on-error
  ```

## Running Tests

```bash
for dir in skills/ark-paper-*/scripts/tests; do
  python -m unittest discover -s "$dir" -v
done
```

## License

Licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE) — free for personal, academic, educational, and non-commercial use. Commercial use is not permitted without a separate license from the author.
