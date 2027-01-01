---
name: ark-paper-draft
description: >-
  Draft and revise academic paper sections in LaTeX using venue profiles,
  one-sentence contribution framing, two-pass refinement, and verified source
  artifacts. Use when writing or polishing LaTeX sections for IEEEtran or
  conference/journal manuscripts. Not for running experiments or replacing
  adversarial pre-submission review.
when_to_use: >-
  Use when drafting, structuring, or revising LaTeX paper sections from
  verified literature and experiment logs.
compatibility: "Windows, macOS, Linux"
metadata:
  author: dangtrannam
  version: "1.5.0"
---

# Paper Drafting

Turn verified literature, `outputs/.drafts/<slug>-experiment-log.md`, and extracted ground-truth facts into a clear, venue-compliant LaTeX manuscript under `papers/<slug>/`.

## Activation Boundary

- Use `ark-paper-draft` to establish the manuscript template, draft sections from verified inputs, enforce self-overlap boundaries, and run two-pass prose refinement.
- Hand off citation searches to `ark-paper-lit`, new experiments or statistical calculations to `ark-paper-exp`, fact reconciliation to `ark-paper-audit`, and adversarial critique to `ark-paper-review`.

## Workflow

1. **Lock the venue profile and compile the base template.** Select a target profile from [venue-profiles.md](./references/venue-profiles.md) (e.g., `IEEEtran-conf`, `IEEEtran-journal`, `IEEEAccess`, `Springer`, or `ML-conf`). Copy the template directory into `papers/<slug>/` and verify it compiles cleanly before adding prose.
2. **Enforce context hygiene.** Draft strictly from pre-verified bridges:
   - `outputs/.drafts/<slug>-experiment-log.md` and `outputs/<slug>-facts.json` (never raw training logs or unverified memory)
   - Verified `.bib` file (convert manual `\bibitem` blocks to `\bibliographystyle{IEEEtran}` + `\bibliography{references}` for IEEE venues)
   - Organized literature map and competitor comparison matrix from `ark-paper-lit`
   - Self-contained vector PDF or high-DPI figures
3. **Establish the Narrative Core first.** Follow [ieee-drafting-checklist.md](./references/ieee-drafting-checklist.md):
   - Lock the one-sentence contribution (**What**, **Why**, **So What**).
   - Design Figure 1 (pipeline or teaser comparison) so the contribution is clear without body text.
   - Draft the 5-sentence abstract and keep Introduction concise so Method begins cleanly.
   - Apply follow-up self-plagiarism guardrails when extending or citing prior work.
4. **Run two-pass refinement.**
   - **Pass 1 (Local):** Write each section and polish clarity, notation definitions, and `booktabs` tables immediately.
   - **Pass 2 (Global):** Read the assembled manuscript to eliminate cross-section redundancy, align terminology, downgrade any claim stronger than its evidence, and check page budget without shrinking fonts or margins.
5. **Run automated gates, tri-modal figure critique, and compile check before handoff.** Compile with the full BibTeX cycle (`pdflatex -> bibtex -> pdflatex -> pdflatex`), execute `ark-paper-audit` (`audit_claims.py verify-hashes` + `check-tex`) and `ark-paper-review` (`audit_latex.py all --venue <profile> --max-pages <limit>`), run the Tri-Modal Figure Audit in [ieee-drafting-checklist.md](./references/ieee-drafting-checklist.md) (numerical match vs. `facts.json`, text/legend/caption fidelity, and 300 DPI / column-width visual quality), and resolve all placeholders, broken refs, missing assets, or layout overflows.

## Definition of Done

- Target sections exist in `papers/<slug>/` with zero `[CITATION NEEDED]`, `TODO`, `TBD`, or `PLACEHOLDER` markers.
- `ark-paper-audit` confirms numbers match `outputs/<slug>-facts.json` and `ark-paper-review` mechanical checks pass (or report any remaining LaTeX compiler unavailability honestly as `blocked`).
