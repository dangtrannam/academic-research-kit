---
name: paper-review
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
  author: GAS_project
  version: "1.2.0"
---

# Paper Review & Adversarial Firewall

Combine deterministic venue-aware LaTeX diagnostics (`audit_latex.py`) with a grounded multi-reviewer scientific critique that catches methodological, leakage, and novelty flaws before submission.

## Activation Boundary

- Use `paper-review` to audit `.tex` structure/syntax/citations/logs/self-overlap (`--venue ieee | ml-conf | thesis`), gather grounded review evidence notes, simulate a multi-reviewer + Area Chair critique, or triage external referee reports.
- Hand off dissertation-only Doctor Axiom rewrites to `thesis-gold-standard`, metric/claim fact-checking to `paper-audit`, and new experiment runs to `paper-exp`.

## Workflow

1. **Run the deterministic mechanical scan first.** Execute `[audit_latex.py](./scripts/audit_latex.py)` with the target venue (and `--against <prior.tex>` for follow-up papers):
   ```bash
   uv run python .agents/plugins/research-kit/skills/paper-review/scripts/audit_latex.py all <tex-path-or-dir> --venue ieee --fail-on-error
   ```
   Triage every flag in context; discard genuine false positives and note why.
2. **Write grounded evidence notes before critiquing.** Save `outputs/.drafts/<slug>-review-evidence.md` recording quoted/paraphrased claims, exact reported metrics, baseline comparisons, split/leakage details, and every local file or URL inspected.
3. **Run the Adversarial Reviewer Firewall.** Follow [reviewer-firewall-rubric.md](./references/reviewer-firewall-rubric.md) to simulate three independent negative-biased reviewers (Methodologist, Domain Critic, Systems Reviewer) plus an Area Chair meta-review. When an independent review subagent is available, delegate this step to avoid author confirmation bias.
4. **Separate blocked verification from paper flaws (and filter OCR noise in external reviews).** If a source PDF, raw log, or linked script cannot be inspected, mark that check `Verification: BLOCKED` rather than guessing. When triaging an external referee or AI review of a compiled PDF, verify every alleged typo, formula bug, or citation claim against raw `.tex`, `pdftotext`, source code, and primary papers first so two-column PDF/OCR hallucinations are rejected before changing prose or launching reruns.
5. **Deliver and verify the final review artifact.** Write `outputs/<slug>-review.md` with Summary, Strengths, Critical/Major/Minor Issues, Reproducibility & Verification, Inline Annotations, Concrete Revision Plan, Recommendation, and Sources, then confirm the file exists on disk.

## Script Usage (`audit_latex.py`)

Pure Python 3 standard library; runs on Windows, macOS, and Linux (`uv run python ...`):
- Full IEEEtran audit (page limit, overfull box, and error exit gate): `audit_latex.py all papers/paper2/main.tex --venue ieee --max-pages 8 --max-overfull-pt 10 --fail-on-error`
- Post-`\maketitle` n-gram self-overlap check against prior paper(s): `audit_latex.py overlap papers/paper2/main.tex --against papers/paper1/main.tex --ngram 7 --fail-on-error`
- ML conference (`natbib`): `audit_latex.py all papers/ml/main.tex --venue ml-conf`
- Single check (e.g. `captions`, `equations`, `headings`, `latex-syntax`, `citations`, `logs`, `overlap`): `audit_latex.py citations papers/paper2/main.tex --venue ieee --json`

## Definition of Done

- `audit_latex.py` output has been reviewed and all true `error`-level LaTeX/citation issues are fixed or surfaced.
- `outputs/.drafts/<slug>-review-evidence.md` and `outputs/<slug>-review.md` both exist on disk with honest `Verification: BLOCKED` markings where evidence could not be checked.
