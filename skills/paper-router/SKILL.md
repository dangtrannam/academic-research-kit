---
name: paper-router
description: >-
  Route academic paper tasks to the owning research-kit skill, assign a topic
  slug, and hand off active workspace artifacts. Use when starting or resuming a
  research paper workflow or when the next step among literature search,
  experiments, claim auditing, LaTeX drafting, or pre-submission review is
  unclear. Not for thesis dissertation formatting or software engineering tasks.
when_to_use: >-
  Use when starting or resuming a paper workflow or selecting the next owning
  skill in research-kit.
compatibility: "Windows, macOS, Linux"
metadata:
  author: GAS_project
  version: "1.0.0"
---

# Paper Router

Classify the user's current paper-writing stage, confirm or reuse the topic slug and venue profile, and route execution directly to the single owning skill.

## Activation Boundary

- Use `paper-router` as the entry point when starting a new paper, resuming after a pause, or deciding which `paper-*` skill owns the next stage.
- Hand off immediately once one owner is identified; do not execute downstream literature sweeps, experiments, audits, drafting, or reviews inside the router.
- Route thesis dissertation formatting or Author-Date `biblatex` reviews to `thesis-gold-standard`. Route non-paper codebase changes to engineering workflows.

## Stage Routing Table

| Paper stage or user intent | Owning skill | Primary inputs | Primary outputs | Gate to advance |
|---|---|---|---|---|
| Related-work search, citation verification, BibTeX generation, competitor comparison matrix | `paper-lit` | Seed references, search queries, topic slug | Verified `.bib`, comparison matrix, `outputs/<slug>.provenance.md` | `fetch_bib.py check-bib` passes; coverage status recorded honestly |
| Claims-to-experiments map, local GPU/Docker runs, Wilson CIs, McNemar tests, experiment log | `paper-exp` | Training/eval scripts, environment confirmation | Raw result JSONs, `experiment_log.md`, computed CIs/tests | Every claim maps to an artifact; stats computed programmatically |
| Reconciling `.tex` numbers/methods against repo JSON/MLflow/code and verifying post-edit fixes | `paper-audit` | JSON/code artifacts, `.tex` or `.md` draft | `outputs/<slug>-facts.json`, `outputs/<slug>-audit.md` | Zero unresolved mismatches or placeholders |
| Drafting or revising LaTeX sections from verified notes, `.bib`, and `experiment_log.md` | `paper-draft` | Venue profile, verified `.bib`, `experiment_log.md`, figures | `papers/<slug>/` LaTeX manuscript | Target sections drafted; ready for audit and review |
| Mechanical LaTeX scan, evidence notes, 3-reviewer + Area Chair adversarial firewall | `paper-review` | Compiled/uncompiled `.tex`, `outputs/<slug>-facts.json` | `outputs/.drafts/<slug>-review-evidence.md`, `outputs/<slug>-review.md` | Mechanical issues triaged; critical flaws addressed or routed back |

## Iterative Workflow and Artifact Layout

The typical lifecycle flows forward and loops back when audits or simulated reviews expose gaps:

```text
paper-router -> paper-lit -> paper-exp -> paper-audit -> paper-draft -> paper-review
                                 ^              ^                           |
                                 └──────────────┴─── iterate on findings ───┘
```

Keep every run scoped by a short lowercase hyphenated `<slug>` (e.g., `paper2-stgcn-fall`):
- Plans and task ledgers: `outputs/.plans/<slug>.md`
- Draft notes and review evidence: `outputs/.drafts/<slug>-*.md`
- Reports, audits, matrices, reviews: `outputs/<slug>*.md`
- Literature provenance sidecar: `outputs/<slug>.provenance.md`
- LaTeX manuscript directory: `papers/<slug>/`

## Handoff Checklist

Before finishing routing, state clearly:
1. Selected owning skill and exact next action.
2. Active `<slug>` and target venue profile (default for applied systems/CV: `IEEEtran-conf`, journal-extensible).
3. Existing verified artifacts to pass forward so the owner does not repeat completed gates.
4. Any missing material decision or blocked prerequisite (such as unconfirmed execution environment or missing source files).

## Definition of Done

Routing is complete when one owning `paper-*` skill is named with its explicit `<slug>`, venue profile, handoff inputs, and expected verification artifact.
