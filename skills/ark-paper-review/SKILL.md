---
name: ark-paper-review
description: >-
  Run venue-aware mechanical LaTeX audits and an adversarial multi-reviewer
  firewall before submission. Use when checking IEEEtran or conference drafts
  for structural issues, citation integrity, or reviewer objections. Not for
  thesis-only formatting rules or running GPU experiments.
when_to_use: >-
  Use when auditing a LaTeX draft mechanically or simulating adversarial
  scientific peer review before submission.
compatibility: "Windows, macOS, Linux; Python 3.10+ (stdlib only)"
metadata:
  author: dangtrannam
  version: "1.4.0"
---

# Paper Review & Adversarial Firewall

Combine deterministic venue-aware LaTeX diagnostics (`audit_latex.py`) with a grounded multi-reviewer scientific critique that catches methodological, leakage, and novelty flaws before submission.

## Activation Boundary

- Use `ark-paper-review` to audit `.tex` structure, syntax, draft hygiene, figure assets, venue sections, citations, logs, and self-overlap (`--venue ieee | ml-conf | thesis`), gather grounded review evidence notes, simulate a multi-reviewer + Area Chair critique, or triage external referee reports.
- Hand off dissertation-only formatting rewrites to dedicated thesis workflows, metric/claim fact-checking to `ark-paper-audit`, and new experiment runs to `ark-paper-exp`.

## Workflow

1. **Run the deterministic mechanical scan first.** Execute `[audit_latex.py](./scripts/audit_latex.py)` with the target venue (and `--against <prior.tex>` for follow-up papers):
   ```bash
   python scripts/audit_latex.py all <tex-path-or-dir> --venue ieee --fail-on-error
   ```
   Triage every flag in context; discard genuine false positives and note why.
2. **Write grounded evidence notes before critiquing.** Save `outputs/.drafts/<slug>-review-evidence.md` recording quoted/paraphrased claims, exact reported metrics, baseline comparisons, split/leakage details, and every local file or URL inspected.
3. **Run the Adversarial Reviewer Firewall.** Follow [reviewer-firewall-rubric.md](./references/reviewer-firewall-rubric.md) to simulate three independent negative-biased reviewers (Methodologist, Domain Critic, Systems Reviewer) plus an Area Chair meta-review. When an independent review subagent is available, delegate this step to avoid author confirmation bias.
4. **Separate blocked verification from paper flaws (and filter OCR noise in external reviews).** If a source PDF, raw log, or linked script cannot be inspected, mark that check `Verification: BLOCKED` rather than guessing. When triaging an external referee or AI review of a compiled PDF, verify every alleged typo, formula bug, or citation claim against raw `.tex`, `pdftotext`, source code, and primary papers first so two-column PDF/OCR hallucinations are rejected before changing prose or launching reruns.
5. **Deliver and verify the final review artifact.** Write `outputs/<slug>-review.md` with Summary, 7-Dimension Readiness Scorecard, Strengths, Critical/Major/Minor Issues, Reproducibility & Verification, Inline Annotations, Concrete Revision Plan, Recommendation, and Sources (plus optional `outputs/<slug>-lessons.md` after convergence), then confirm the file exists on disk.

## Script Usage (`audit_latex.py`)

Pure Python 3 standard library; runs on Windows, macOS, and Linux (invoke `scripts/audit_latex.py` relative to this skill directory):
- Full IEEEtran audit (hygiene, figure assets, sections, syntax, citations, logs, page limit, overfull box): `scripts/audit_latex.py all papers/<slug>/main.tex --venue ieee --max-pages 8 --max-overfull-pt 10 --fail-on-error`
- Post-`\maketitle` n-gram self-overlap check against prior paper(s): `scripts/audit_latex.py overlap papers/<slug>/main.tex --against papers/<prior-slug>/main.tex --ngram 7 --fail-on-error`
- ML conference (`natbib`, `Limitations` & `Broader Impact`/`Ethics` checks): `scripts/audit_latex.py all papers/<slug>/main.tex --venue ml-conf`
- Single check (`captions`, `equations`, `headings`, `latex-syntax`, `hygiene`, `assets`, `sections`, `citations`, `logs`, `overlap`): `scripts/audit_latex.py hygiene papers/<slug>/main.tex --fail-on-error`

## Definition of Done

- `audit_latex.py` output has been reviewed and all true `error`-level LaTeX/citation issues are fixed or surfaced.
- `outputs/.drafts/<slug>-review-evidence.md` and `outputs/<slug>-review.md` both exist on disk with honest `Verification: BLOCKED` markings where evidence could not be checked.
