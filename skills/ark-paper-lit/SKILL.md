---
name: ark-paper-lit
description: >-
  Run saturated academic literature reviews, fetch and validate programmatic
  BibTeX entries, log provenance sidecars, and build competitor comparison
  matrices. Use when discovering prior art, confirming a research gap, or
  verifying citations for a paper. Not for drafting manuscript prose or
  executing training experiments.
when_to_use: >-
  Use when searching literature, verifying citations, generating BibTeX, or
  building a competitor comparison matrix.
compatibility: "Windows, macOS, Linux; Python 3.10+ (stdlib only)"
metadata:
  author: dangtrannam
  version: "1.5.0"
---

# Paper Literature & Provenance

Discover primary sources across iterative search rounds, fetch verifiable BibTeX programmatically, compare competing works in a structured matrix, and record honest search coverage.

## Activation Boundary

- Use `ark-paper-lit` for prior-art sweeps, saturation checks, BibTeX generation/validation, head-to-head competitor comparison matrices, and `.provenance.md` sidecars.
- Hand off Stage 0 topic scoping and Semantic Scholar citation-graph/impact exploration to `ark-paper-init`, experimental design and statistical runs to `ark-paper-exp`, claim-to-code auditing to `ark-paper-audit`, and LaTeX prose drafting to `ark-paper-draft`.

## Workflow

1. **Seed from existing artifacts.** Inspect existing `.bib` files, reference PDFs, and prior papers in the repository before querying external APIs.
2. **Run 2-3 round breadth-depth-targeted search.**
   - **Round 1 (Breadth):** 4-6 distinct queries covering method, problem domain, baselines, and deployment constraints.
   - **Round 2 (Depth):** Follow terminology, cited references, and contradictory findings uncovered in Round 1.
   - **Round 3 (Targeted):** Fill missing baselines and recent work (last 6-12 months). Stop when >80% of returned papers are already collected.
   - Respect API limits (arXiv at least 3s between calls; Semantic Scholar at least 1s). If HTTP 429 or network errors block saturation, record coverage as `unverified` or `blocked` rather than claiming novelty.
3. **Verify every citation (5-step rule).** Never write BibTeX from memory. For each cited work:
   1. Search via arXiv / CrossRef / Semantic Scholar or `[fetch_bib.py](./scripts/fetch_bib.py)`.
   2. Confirm existence in at least 2 independent sources when possible.
   3. **Published-first retrieval:** Prefer peer-reviewed publisher DOIs (`fetch_bib.py doi`) over arXiv preprints. When starting from an arXiv ID, inspect stderr `% NOTE` lines and run `fetch_bib.py verify-bib <refs.bib> --check-published` (CrossRef/OpenAlex lookup) to promote published works to their canonical DOI (`@article`/`@inproceedings`). Retain arXiv entries only when no peer-reviewed version exists, and label them explicitly as preprints when comparing metrics.
   4. Confirm the specific claim you intend to cite actually appears in the paper text or abstract.
   5. Add the entry to `.bib`; if any step fails, insert `[CITATION NEEDED]` or `\cite{PLACEHOLDER_authorYear_verify}` and surface it explicitly.
4. **Synthesize matrix and provenance.** Build the competitor comparison matrix and `outputs/<slug>.provenance.md` using [provenance-and-matrix-template.md](./references/provenance-and-matrix-template.md).
5. **Validate `.bib` statically and verify live metadata.** Run offline syntax validation first, then live 3-layer verification (`arXiv ID -> CrossRef DOI -> OpenAlex title`) to detect fabricated, mismatched, or retracted entries:
   ```bash
   python scripts/fetch_bib.py check-bib <refs.bib>
   python scripts/fetch_bib.py verify-bib <refs.bib> --fail-on-hallucinated
   ```

## Script Usage (`fetch_bib.py`)

Pure Python 3 standard library; runs on Windows, macOS, and Linux (invoke `scripts/fetch_bib.py` relative to this skill directory):
- Search arXiv (words AND-joined; quote phrases): `scripts/fetch_bib.py arxiv "\"graph neural network\" benchmark" --max 10 --sort date`
- Search arXiv with boolean syntax: `scripts/fetch_bib.py arxiv --raw-query 'all:"graph neural network" AND (all:"benchmark" OR all:"cross-dataset")' --delay 3.5`
- Fetch version-pinned arXiv BibTeX: `scripts/fetch_bib.py arxiv-bib 2503.06938v1 2506.17332v1`
- Fetch BibTeX for one or more DOIs (CrossRef primary with retraction/`update-to` warnings, content-negotiation fallback): `scripts/fetch_bib.py doi 10.1109/ACCESS.2021.3058219 --delay 0.5`
- Validate `.bib` file offline: `scripts/fetch_bib.py check-bib papers/<slug>/references.bib`
- Live 3-layer citation verification (`VERIFIED` / `SUSPICIOUS` / `HALLUCINATED` / `BLOCKED`) with optional published-DOI upgrade check for arXiv entries: `scripts/fetch_bib.py verify-bib papers/<slug>/references.bib --delay 0.35 --check-published --fail-on-hallucinated`

## Definition of Done

- All planned search rounds executed or honest `blocked`/`unverified` gaps logged in `outputs/<slug>.provenance.md`.
- Competitor matrix distinguishes verified metrics, evaluation protocols, and caveats per source.
- Target `.bib` passes `fetch_bib.py check-bib` with zero errors and `fetch_bib.py verify-bib` with zero `HALLUCINATED` entries (any network/rate-limit `BLOCKED` entries logged honestly).
