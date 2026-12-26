# academic-research-kit

An artifact-verified academic paper production plugin for AI coding agents (Antigravity and Claude Code). It enforces early-stage arXiv/Semantic Scholar discovery, provenance-backed literature search, leakage-free experiment logging, deterministic claim-to-JSON auditing, venue-aware LaTeX drafting, and an adversarial multi-reviewer firewall—powered by five zero-dependency Python 3 standard-library CLI scripts.

## Repository Structure

```text
academic-research-kit/
├── plugin.json                     # Antigravity plugin manifest
├── .claude-plugin/plugin.json      # Claude Code plugin manifest
├── rules/
│   └── AGENTS.md                   # Cross-skill invariants (provenance, traceability, venue separation)
└── skills/
    ├── ark-paper-router/           # Stage classifier and artifact handoff
    ├── ark-paper-init/             # Stage 0 topic discovery + scripts/discover_papers.py (arXiv + Semantic Scholar)
    ├── ark-paper-lit/              # Saturated lit search + scripts/fetch_bib.py
    ├── ark-paper-exp/              # Experiment contracts + scripts/compute_stats.py
    ├── ark-paper-audit/            # Fact extraction & reconciliation + scripts/audit_claims.py
    ├── ark-paper-draft/            # Venue-profiled LaTeX drafting + checklists
    └── ark-paper-review/           # Mechanical LaTeX audit + scripts/audit_latex.py + reviewer firewall
```

## Workflow Chain

```text
ark-paper-router -> [ark-paper-init] -> ark-paper-lit -> ark-paper-exp (+ extract-facts) -> ark-paper-draft -> ark-paper-audit -> ark-paper-review
                                                              ^                                                      ^                   |
                                                              └──────────────────────────────────────────────────────┴──── iterate ──────┘
```

1. **`ark-paper-router`** — Classifies the current paper stage and hands off to the single owning skill with active artifacts and `<slug>`.
2. **`ark-paper-init`** — Stage 0 research discovery: scans arXiv preprints, inspects Semantic Scholar citation counts/graphs and author profiles, and writes `outputs/.plans/<slug>.md`.
3. **`ark-paper-lit`** — Saturated literature search, programmatic arXiv/CrossRef/DOI BibTeX fetching and retraction checks, competitor comparison matrix, and `.provenance.md` sidecar.
4. **`ark-paper-exp`** — Claims-to-experiments contract, local GPU/Docker replication guardrails, Wilson CIs / McNemar / multi-seed / Holm-Bonferroni stats, and `outputs/.drafts/<slug>-experiment-log.md`.
5. **`ark-paper-draft`** — Narrative-first LaTeX drafting under pluggable venue profiles (`IEEEtran-conf`, `IEEEtran-journal`, `Springer`, `ML-conf`).
6. **`ark-paper-audit`** — Deterministic extraction of role-tagged ground-truth facts from JSON artifacts (feeding `ark-paper-draft`), reconciliation against `.tex` claims, and post-edit verification on disk.
7. **`ark-paper-review`** — Venue-aware mechanical LaTeX scan (citations, syntax, overfull boxes, page limits, post-`\maketitle` n-gram self-overlap) plus a 3-reviewer + Area Chair adversarial firewall.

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

All five scripts require only **Python 3.10+** (pure standard library, tested on Linux, macOS, and Windows). Run them from your project root (adjusting `<plugin-dir>` to where this repo is installed, e.g., `.agents/plugins/academic-research-kit`):

- **Discover seed papers, citation graphs, and author impact (`ark-paper-init`):**
  ```bash
  python <plugin-dir>/skills/ark-paper-init/scripts/discover_papers.py arxiv "graph neural network" --category cs.LG --sort date --max 10
  python <plugin-dir>/skills/ark-paper-init/scripts/discover_papers.py s2-paper arXiv:2402.03300
  python <plugin-dir>/skills/ark-paper-init/scripts/discover_papers.py s2-citations arXiv:2402.03300 --limit 10
  ```

- **Fetch arXiv/DOI BibTeX or validate a `.bib` file (`ark-paper-lit`):**
  ```bash
  python <plugin-dir>/skills/ark-paper-lit/scripts/fetch_bib.py arxiv-bib 2503.06938v1
  python <plugin-dir>/skills/ark-paper-lit/scripts/fetch_bib.py doi 10.1109/ACCESS.2021.3058219
  python <plugin-dir>/skills/ark-paper-lit/scripts/fetch_bib.py check-bib papers/<slug>/references.bib
  ```

- **Compute 95% Wilson CIs, exact McNemar tests, multi-seed median/IQR, and Holm-Bonferroni p-values (`ark-paper-exp`):**
  ```bash
  python <plugin-dir>/skills/ark-paper-exp/scripts/compute_stats.py wilson 69 70 --confidence 0.95
  python <plugin-dir>/skills/ark-paper-exp/scripts/compute_stats.py from-eval eval_bench_a.json eval_bench_b.json --latex
  python <plugin-dir>/skills/ark-paper-exp/scripts/compute_stats.py holm M0_vs_M4=0.0107 TCN_vs_M4=0.0051
  ```

- **Extract role-tagged facts and reconcile `.tex` numbers (`ark-paper-audit`):**
  ```bash
  python <plugin-dir>/skills/ark-paper-audit/scripts/audit_claims.py extract-facts outputs/results --out outputs/<slug>-facts.json
  python <plugin-dir>/skills/ark-paper-audit/scripts/audit_claims.py check-tex papers/<slug>/main.tex --facts outputs/<slug>-facts.json
  ```

- **Audit a LaTeX manuscript and check n-gram self-overlap (`ark-paper-review`):**
  ```bash
  python <plugin-dir>/skills/ark-paper-review/scripts/audit_latex.py all papers/<slug>/main.tex --venue ieee --max-pages 8 --against papers/<prior-slug>/main.tex --fail-on-error
  ```

## Running Tests

```bash
for dir in skills/ark-paper-*/scripts/tests; do
  python -m unittest discover -s "$dir" -v
done
```

## License

Licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE) — free for personal, academic, educational, and non-commercial use. Commercial use is not permitted without a separate license from the author.
