---
name: ark-paper-init
description: >-
  Explore a new research topic, scan arXiv and OpenAlex works, run a Stage-0
  novelty pre-screen, inspect Semantic Scholar citation graphs, and produce an
  initial research brief with a proposed topic slug. Use at Stage 0 before
  committing to a full literature matrix or experiments. Not for BibTeX
  validation, claim auditing, or LaTeX drafting.
when_to_use: >-
  Use when starting a brand-new paper idea, exploring arXiv, OpenAlex, or
  Semantic Scholar for seed papers, pre-screening topic overlap, or scoping a
  research gap and topic slug.
compatibility: "Windows, macOS, Linux; Python 3.10+ (stdlib only)"
metadata:
  author: dangtrannam
  version: "1.4.0"
---

# Paper Research Init & Discovery

Scope a new research direction before committing to full literature saturation or experiments by scanning recent arXiv and OpenAlex works, running a heuristic Stage-0 novelty pre-screen, inspecting Semantic Scholar citation neighborhoods, and locking an initial topic `<slug>` via a Best-of-3 framing selection.

## Activation Boundary

- Use `ark-paper-init` at Stage 0 when exploring an open topic, finding landmark or recent seed papers, pre-screening overlap, checking citation impact / influential citations / author track records, or drafting `outputs/.plans/<slug>.md`.
- Hand off to `ark-paper-lit` once the topic `<slug>` and seed papers are chosen and you need saturated multi-round search, BibTeX generation/validation, a competitor comparison matrix, and `outputs/<slug>.provenance.md`.
- Hand off to `ark-paper-exp` for experiment design and statistical analysis, `ark-paper-audit` for claim-to-JSON verification, and `ark-paper-draft` for LaTeX writing.

## Workflow

1. **Run an initial breadth scan via OpenAlex and arXiv.** Query [discover_papers.py](./scripts/discover_papers.py) (`openalex` and `arxiv` subcommands). OpenAlex offers 10,000 free requests/day across arXiv, CrossRef, and PubMed (`OPENALEX_EMAIL` / `OPENALEX_API_KEY` optional), serving as a reliable primary or fallback when Semantic Scholar rate-limits. Flag withdrawn/retracted papers and preserve versioned arXiv IDs (e.g., `2402.03300v1`).
2. **Pre-screen overlap and map the citation neighborhood.**
   - Run `discover_papers.py novelty "<candidate hypothesis>" --source both` for an `inferred` lexical/sequence overlap pre-screen (`go` / `differentiate` / `high-overlap`) before investing in deeper rounds.
   - Look up key seed papers with `s2-paper`, trace backward foundations (`s2-references`) and forward follow-ups (`s2-citations`), and optionally inspect leading groups (`s2-author`).
   - Respect rate limits (arXiv ~3s; Semantic Scholar ~1s or `S2_API_KEY`). Log HTTP 429 or offline failures honestly as `blocked` rather than guessing metrics or declaring novelty.
3. **Run a Best-of-3 Contribution Framing comparison.** Draft 3 distinct candidate framings (e.g., empirical protocol audit, algorithmic/architectural variant, systems/deployment Pareto trade-off), score each 1–5 on **Novelty**, **Feasibility**, and **Evidence Fit**, and select the strongest angle before locking scope.
4. **Synthesize the Stage 0 research brief and hand off.** Write `outputs/.plans/<slug>.md` using [research-brief-template.md](./references/research-brief-template.md) and pass the confirmed `<slug>`, target venue, and seed IDs/DOIs to `ark-paper-lit`.

## Script Usage (`discover_papers.py`)

Pure Python 3 standard library; runs on Windows, macOS, and Linux (invoke `scripts/discover_papers.py` relative to this skill directory):
- Search OpenAlex (high rate limit, inverted-abstract reconstruction): `scripts/discover_papers.py openalex "graph neural network benchmark" --limit 10 --year-min 2023 --sort citations`
- Stage-0 heuristic novelty pre-screen (`inferred`): `scripts/discover_papers.py novelty "Subject-disjoint ST-GCN fall detection benchmark" --source both --year-min 2020`
- Search arXiv by keywords/category/sort: `scripts/discover_papers.py arxiv "graph neural network" --category cs.LG --sort date --max 10`
- Fetch specific arXiv IDs: `scripts/discover_papers.py arxiv --id 2402.03300,2401.12345`
- Search Semantic Scholar with impact counts: `scripts/discover_papers.py s2-search "graph neural network benchmark" --limit 10 --year 2023-2026`
- Inspect a paper's impact & metadata: `scripts/discover_papers.py s2-paper arXiv:2402.03300`
- List forward citations / backward references: `scripts/discover_papers.py s2-citations arXiv:2402.03300 --limit 15` / `s2-references`
- Look up an author profile: `scripts/discover_papers.py s2-author "Yann LeCun" --limit 5`

## Definition of Done

- Initial OpenAlex, arXiv, and/or Semantic Scholar discovery queries and `novelty` pre-screen are executed (or rate-limit blocks logged honestly as `blocked`).
- `outputs/.plans/<slug>.md` records the Best-of-3 framing selection, proposed `<slug>`, target venue profile, verified seed papers, and `inferred` gap hypotheses ready for `ark-paper-lit`.
