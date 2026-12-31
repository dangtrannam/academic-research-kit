# Academic Research Kit Rules

Durable cross-skill invariants for artifact-verified academic paper production using `academic-research-kit`.

## 1. Provenance and Honesty
- Mark every literature sweep, empirical claim, and review check with an explicit status tag: `verified`, `unverified`, `blocked`, or `inferred`.
- Record blocked or rate-limited checks (for example arXiv/Semantic Scholar HTTP 429) honestly in `outputs/<slug>.provenance.md`; never declare a research gap novel from an unsaturated or failed search.

## 2. Zero Memory-Generated Citations
- Never synthesize BibTeX keys or bibliographic metadata from memory.
- Fetch every entry programmatically (arXiv Atom API, DOI content negotiation, or CrossRef) and verify in-text claim support before removing `[CITATION NEEDED]` or placeholder keys.

## 3. Claim-to-Artifact Traceability
- Every numeric metric in tables or prose must trace to a tracked repository artifact (JSON, CSV, MLflow run, or script output) verified via `ark-paper-audit`.
- Compute confidence intervals and significance tests programmatically rather than estimating by hand.

## 4. Venue Separation
- Keep conference/journal conventions separate from thesis dissertation rules.
- For `IEEEtran` papers: use numbered `\cite{}` with BibTeX (`\bibliographystyle{IEEEtran}`) and co-author `"We"` voice; never apply dissertation-only rules (singular `"I"`, `biblatex`/`biber`, or banning `[1]`/`\cite{}`).

## 5. Self-Overlap Guardrail
- For follow-up or extension papers building on prior work, cite the prior paper explicitly as the baseline, reuse zero verbatim prose, and keep the unit of contribution strictly disjoint.

## 6. Workspace Artifact Convention
- Derive a short lowercase hyphenated `<slug>` (at most 5 words, no spaces) for each paper effort:
  - Plans: `outputs/.plans/<slug>.md`
  - Draft notes and evidence logs: `outputs/.drafts/<slug>-*.md`
  - Multi-run experiment outputs (recommended for new runs): `outputs/<slug>/runs/<run-id>/` (`results.json`, `hardware_profile.json`); existing flat result directories (e.g., `outputs/<slug>-results/`) remain fully supported by `audit_claims.py`
  - Reports, matrices, audits, and reviews: `outputs/<slug>*.md`
  - Provenance sidecars: `outputs/<slug>.provenance.md`
  - LaTeX manuscripts: `papers/<slug>/`
