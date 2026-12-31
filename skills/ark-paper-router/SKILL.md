---
name: ark-paper-router
description: >-
  Route academic paper tasks to the owning academic-research-kit skill, assign
  a topic slug, and hand off active workspace artifacts. Use when starting or
  resuming a research paper workflow or when the next step among literature
  search, experiments, claim auditing, LaTeX drafting, or pre-submission review
  is unclear. Not for thesis dissertation formatting or software engineering
  tasks.
when_to_use: >-
  Use when starting or resuming a paper workflow or selecting the next owning
  skill in academic-research-kit.
compatibility: "Windows, macOS, Linux"
metadata:
  author: dangtrannam
  version: "1.4.0"
---

# Paper Router

Classify the user's current paper-writing stage, confirm or reuse the topic slug and venue profile, and route execution directly to the single owning skill.

## Activation Boundary

- Use `ark-paper-router` as the entry point when starting a new paper, resuming after a pause, or deciding which `ark-paper-*` skill owns the next stage.
- Hand off immediately once one owner is identified; do not execute downstream literature sweeps, experiments, audits, drafting, or reviews inside the router.
- Load only the active stage's `SKILL.md`, references, and scripts; defer downstream stages until the current gate passes.
- Route thesis dissertation formatting or Author-Date `biblatex` reviews to dedicated thesis workflows. Route non-paper codebase changes to engineering workflows.

## Stage Routing Table

| Paper stage or user intent | Owning skill | Primary inputs | Primary outputs | Gate to advance |
|---|---|---|---|---|
| Stage 0 topic discovery, OpenAlex/arXiv/S2 exploration, heuristic novelty pre-screen, Best-of-3 framing | `ark-paper-init` | Research idea, seed keywords, or seed paper IDs | `outputs/.plans/<slug>.md` (brief, Best-of-3 framing, seed papers, `<slug>`) | Proposed `<slug>`, target venue, and verified seed papers recorded |
| Related-work search, 3-layer live citation verification, BibTeX generation, competitor matrix | `ark-paper-lit` | Seed references, search queries, topic slug | Verified `.bib`, `outputs/<slug>-lit-matrix.md`, `outputs/<slug>.provenance.md` | `check-bib` and `verify-bib` pass; coverage status recorded honestly |
| Claims/conditions contract, 3-phase offline Docker or local runs, `exp_harness.py`, CIs/tests | `ark-paper-exp` | Training/eval scripts, environment confirmation | `outputs/<slug>/runs/<run-id>/` or flat JSONs, `outputs/.drafts/<slug>-experiment-log.md` | Claims map to artifacts; stats & `PaperMode` gate verified |
| Drafting or revising LaTeX sections and tri-modal figure checks from verified bridges | `ark-paper-draft` | Venue profile, verified `.bib`, experiment log, `outputs/<slug>-facts.json`, figures | `papers/<slug>/` LaTeX manuscript | Target sections drafted and compiled; figures pass tri-modal check |
| Extracting hash-tracked JSON/CSV `facts.json` and reconciling `.tex` percentages, scalars, and conditions | `ark-paper-audit` | JSON/CSV/code artifacts, `.tex` or `.md` draft | `outputs/<slug>-facts.json`, `outputs/<slug>-audit.md` | `verify-hashes` and `check-tex` report zero unresolved mismatches |
| Mechanical LaTeX scan (`hygiene`/`assets`/`sections`/syntax/citations/overlap), 3-reviewer firewall + scorecard | `ark-paper-review` | Compiled/uncompiled `.tex`, `outputs/<slug>-facts.json` | `outputs/.drafts/<slug>-review-evidence.md`, `outputs/<slug>-review.md`, optional `outputs/<slug>-lessons.md` | Mechanical errors fixed; critical flaws addressed or routed back |

## Subscription-Native Co-Pilot Collaboration Modes

All stages run natively inside the host coding agent session (Claude Code / Antigravity) with zero external LLM API keys:
- **`co-pilot` (default):** Pause for human confirmation at Stage 0 scope lock (`outputs/.plans/<slug>.md`), experiment environment pre-flight, and pre-submission review triage.
- **`gate-only`:** Advance across stages automatically while deterministic CLI gates pass; pause only on critical blockers (`BLOCKED` APIs, unconfirmed compute/Docker execution, `audit_claims.py` mismatches, or a `PaperMode` downgrade).
- **`step-by-step`:** Pause for explicit user review at every single stage handoff.

## Iterative Workflow and Artifact Layout

```text
ark-paper-router -> [ark-paper-init] -> ark-paper-lit -> ark-paper-exp (+ extract-facts) -> ark-paper-draft -> ark-paper-audit -> ark-paper-review
                                                              ^                                                      ^                   |
                                                              └──────────────────────────────────────────────────────┴──── iterate ──────┘
```

Keep every run scoped by a short lowercase hyphenated `<slug>` (e.g., `graph-protocol-eval`):
- Plans and task ledgers: `outputs/.plans/<slug>.md`
- Draft notes and review evidence: `outputs/.drafts/<slug>-*.md`
- Multi-run experiment directories (recommended for new runs; flat folders stay supported): `outputs/<slug>/runs/<run-id>/`
- Reports, audits, matrices, reviews, and optional post-paper lessons: `outputs/<slug>*.md`
- Literature provenance sidecar: `outputs/<slug>.provenance.md`
- LaTeX manuscript directory: `papers/<slug>/`

## Handoff Checklist

Before finishing routing, state clearly:
1. Selected owning skill, active collaboration mode (`co-pilot`, `gate-only`, or `step-by-step`), and exact next action.
2. Active `<slug>` and target venue profile (e.g., `IEEEtran-conf`, `IEEEtran-journal`, `Springer`, or `ML-conf`).
3. Existing verified artifacts to pass forward so the owner does not repeat completed gates.
4. Any missing material decision or blocked prerequisite (such as unconfirmed execution environment or missing source files).

## Definition of Done

Routing is complete when one owning `ark-paper-*` skill is named with its explicit `<slug>`, venue profile, handoff inputs, and expected verification artifact.
