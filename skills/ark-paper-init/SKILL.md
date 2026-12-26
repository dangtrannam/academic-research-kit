---
name: ark-paper-init
description: >-
  Explore a new research topic, scan recent arXiv preprints, inspect Semantic
  Scholar citation graphs and author impact, and produce an initial research
  brief with a proposed topic slug. Use at Stage 0 before committing to a full
  literature matrix or experiments. Not for BibTeX validation, claim auditing,
  or LaTeX drafting.
when_to_use: >-
  Use when starting a brand-new paper idea, exploring arXiv or Semantic Scholar
  for high-impact seed papers, or scoping a research gap and topic slug.
compatibility: "Windows, macOS, Linux; Python 3.10+ (stdlib only)"
metadata:
  author: dangtrannam
  version: "1.3.0"
---

# Paper Research Init & Discovery

Scope a new research direction before committing to full literature saturation or experiments by scanning recent arXiv work, inspecting Semantic Scholar citation impact and forward/backward citation graphs, and locking an initial topic `<slug>` and research brief.

## Activation Boundary

- Use `ark-paper-init` at Stage 0 when exploring an open topic, finding landmark or recent seed papers, checking citation impact / influential citations / author track records, or drafting an initial `outputs/.plans/<slug>.md` research brief.
- Hand off to `ark-paper-lit` once the topic `<slug>` and seed papers are chosen and you need saturated multi-round search, BibTeX generation/validation, a competitor comparison matrix, and `outputs/<slug>.provenance.md`.
- Hand off to `ark-paper-exp` for experiment design and statistical analysis, `ark-paper-audit` for claim-to-JSON verification, and `ark-paper-draft` for LaTeX writing.

## Workflow

1. **Run an initial breadth scan on arXiv.** Query recent and high-relevance preprints with `[discover_papers.py](./scripts/discover_papers.py)` (`arxiv` subcommand). Flag any withdrawn or retracted papers immediately and preserve versioned arXiv IDs (e.g., `2402.03300v1`).
2. **Assess impact and map the citation neighborhood via Semantic Scholar.**
   - Look up key seed papers with `s2-paper` (citation count, influential citations, venue, open-access PDF, external IDs).
   - Trace backward foundations (`s2-references`) and forward follow-ups (`s2-citations`) to see how the field evolved.
   - Optionally inspect leading groups or authors (`s2-author`).
   - Respect rate limits (arXiv: ~3s between requests; Semantic Scholar: ~1s unauthenticated, or set `S2_API_KEY`). If HTTP 429 or network errors occur, record the check honestly as `blocked` instead of guessing metrics.
3. **Synthesize the Stage 0 research brief.** Write `outputs/.plans/<slug>.md` using [research-brief-template.md](./references/research-brief-template.md) with the candidate research question, verified seed papers, tentative gap hypotheses (`inferred` until `ark-paper-lit` saturates), target venue profile, and proposed `<slug>`.
4. **Hand off to `ark-paper-lit`.** Pass the confirmed `<slug>`, target venue, and seed paper IDs/DOIs to `ark-paper-lit` for formal literature saturation and BibTeX verification.

## Script Usage (`discover_papers.py`)

Pure Python 3 standard library; runs on Windows, macOS, and Linux (invoke `scripts/discover_papers.py` relative to this skill directory):
- Search arXiv by keywords/category/sort: `scripts/discover_papers.py arxiv "graph neural network" --category cs.LG --sort date --max 10`
- Fetch specific arXiv IDs: `scripts/discover_papers.py arxiv --id 2402.03300,2401.12345`
- Search Semantic Scholar with impact counts: `scripts/discover_papers.py s2-search "graph neural network benchmark" --limit 10 --year 2023-2026`
- Inspect a paper's impact & metadata: `scripts/discover_papers.py s2-paper arXiv:2402.03300`
- List forward citations (who cited it): `scripts/discover_papers.py s2-citations arXiv:2402.03300 --limit 15`
- List backward references (what it cites): `scripts/discover_papers.py s2-references arXiv:2402.03300 --limit 15`
- Look up an author profile: `scripts/discover_papers.py s2-author "Yann LeCun" --limit 5`

## Definition of Done

- Initial arXiv and Semantic Scholar discovery queries are executed (or any rate-limit blocks are logged honestly as `blocked`).
- `outputs/.plans/<slug>.md` records the proposed `<slug>`, target venue profile, verified seed papers (with versioned arXiv IDs or DOIs), and tentative gap hypotheses ready for `ark-paper-lit`.
