---
name: ark-paper-audit
description: >-
  Reconcile paper claims, tables, hyperparameters, and code defaults against
  tracked repository JSONs and verify edits on disk. Use when auditing paper
  numbers against experimental artifacts or proving unsupported claims were
  removed. Not for running new GPU experiments or simulating peer reviews.
when_to_use: >-
  Use when verifying paper numbers against experiment JSONs, checking
  code-vs-prose consistency, or verifying post-edit fixes on disk.
compatibility: "Windows, macOS, Linux; Python 3.10+ (stdlib only)"
metadata:
  author: dangtrannam
  version: "1.2.0"
---

# Paper Claim-to-Artifact Audit

Ensure every quantitative claim, hyperparameter, and algorithmic detail in the manuscript traces directly to an inspected repository artifact, and verify every revision on disk.

## Activation Boundary

- Use `ark-paper-audit` to extract ground-truth facts from JSON results, reconcile `.tex` or `.md` numbers against those facts, check code-vs-prose fidelity, and prove post-edit fixes landed.
- Hand off missing statistical calculations or training reruns to `ark-paper-exp`, citation fetching to `ark-paper-lit`, and adversarial peer review to `ark-paper-review`.

## Workflow

1. **Build the ground-truth fact manifest.** Run `[audit_claims.py](./scripts/audit_claims.py) extract-facts` over all relevant evaluation, HPO, and error-analysis JSON files to produce `outputs/<slug>-facts.json` (schema: `{"generated_from": [...], "facts": [{"source", "category", "key", "role", "value", "pct"?}]}`).
2. **Reconcile manuscript claims against facts.** Run `audit_claims.py check-tex` on `.tex` or `.md` files to flag placeholder markers (`[CITATION NEEDED]`, `TODO`, `TBD`, `PLACEHOLDER`, `??`) and reconcile percentage claims by role (`primary` point estimates by default, `spread` after `\pm`/`SD`/`IQR`, and `bound` inside `[lo, hi]`, avoiding coincidental CI-bound saturation; pass `--include-bounds` only when matching standalone bound prose).
3. **Inspect code-vs-prose fidelity manually.** Compare claimed hyperparameters, window sizes, split disjointness logic, preprocessing flags, model defaults, non-percentage scalar claims (latency in `ms`, binary `MiB`/`GiB` vs. decimal `MB`/`GB` sizes, ratio multipliers), and equation fallback constants against actual training/export scripts. Record mismatches, omissions, and reproduction risks in `outputs/<slug>-audit.md` using [audit-report-template.md](./references/audit-report-template.md).
4. **Verify edits on disk.** After fixing mismatches or downgrading unsupported claims, run `audit_claims.py verify-edits` with `--absent` and `--present` assertions before marking any finding `verified`.

## Script Usage (`audit_claims.py`)

Pure Python 3 standard library; runs on Windows, macOS, and Linux (invoke `scripts/audit_claims.py` relative to this skill directory):
- Extract facts from JSON files or directories: `scripts/audit_claims.py extract-facts eval_bench_a.json hpo_results.json --out outputs/<slug>-facts.json`
- Check `.tex` numbers and placeholders (default `--tolerance 0.05` pp, role-filtered; add `--include-bounds` to allow standalone spread/CI matches): `scripts/audit_claims.py check-tex papers/<slug>/main.tex --facts outputs/<slug>-facts.json`
- Verify removed/added strings on disk: `scripts/audit_claims.py verify-edits papers/<slug>/main.tex --absent "[CITATION NEEDED]" --present "98.57"`

## Definition of Done

- `outputs/<slug>-facts.json` exists and captures all ground-truth experiment artifacts.
- `audit_claims.py check-tex` reports zero unresolved placeholders or unexplained numeric mismatches (or unmatched external baseline values are explicitly cited).
- `outputs/<slug>-audit.md` documents claim-to-artifact mapping, code-vs-prose findings, and post-edit verification status.
