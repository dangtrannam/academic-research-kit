---
name: ark-paper-audit
description: >-
  Reconcile paper claims, tables, hyperparameters, and code defaults against
  tracked repository JSON and CSV artifacts, verify SHA-256 source checksums,
  and verify edits on disk. Use when auditing paper numbers against
  experimental artifacts or proving unsupported claims were removed. Not for
  running new GPU experiments or simulating peer reviews.
when_to_use: >-
  Use when verifying paper numbers against experiment JSON or CSV files,
  checking SHA-256 artifact freshness, auditing strict-section scalars, or
  verifying post-edit fixes on disk.
compatibility: "Windows, macOS, Linux; Python 3.10+ (stdlib only)"
metadata:
  author: dangtrannam
  version: "1.5.0"
---

# Paper Claim-to-Artifact Audit

Ensure every quantitative claim, hyperparameter, and algorithmic detail in the manuscript traces directly to a hash-verified repository JSON or CSV artifact, and verify every revision on disk.

## Activation Boundary

- Use `ark-paper-audit` to extract ground-truth facts and SHA-256 checksums from JSON/CSV results, reconcile `.tex` or `.md` percentages, strict-section scalars, and ablation condition names against those facts, check code-vs-prose fidelity, and prove post-edit fixes landed.
- Hand off missing statistical calculations or training reruns to `ark-paper-exp`, citation fetching to `ark-paper-lit`, and adversarial peer review to `ark-paper-review`.

## Workflow

1. **Build and hash-verify the ground-truth fact manifest.** Run `[audit_claims.py](./scripts/audit_claims.py) extract-facts` over evaluation JSONs, CSV summaries, or run directories to produce `outputs/<slug>-facts.json` (recording `generated_from`, SHA-256 `source_hashes`, and role-tagged `facts`). Before re-auditing an existing `facts.json`, run `audit_claims.py verify-hashes` to detect modified or missing source files.
2. **Reconcile manuscript claims against facts.** Run `audit_claims.py check-tex` on `.tex` or `.md` files to flag placeholder markers (`[CITATION NEEDED]`, `TODO`, `TBD`, `PLACEHOLDER`, `??`) and reconcile percentage claims by role (`primary`, `spread`, `bound`) with `strict` vs. `lenient` section tagging (pass `--strict-sections-only` to focus repeated passes on Results/Experiments/Ablation sections). Add `--check-scalars` and `--conditions` (or `--conditions-from-facts`) to audit non-percentage decimals/measurements (`ms`, `MiB`, F1 decimals) and table row condition names in strict sections (`Results`, `Experiments`, `Evaluation`, `Ablation`) and tables.
3. **Inspect code-vs-prose fidelity manually.** Compare claimed hyperparameters, window sizes, split disjointness logic, preprocessing flags, model defaults, binary `MiB`/`GiB` vs. decimal `MB`/`GB` units, and equation fallback constants against training/export scripts. Record findings in `outputs/<slug>-audit.md` using [audit-report-template.md](./references/audit-report-template.md).
4. **Verify edits on disk.** After fixing mismatches or downgrading unsupported claims, run `audit_claims.py verify-edits` with `--absent` and `--present` assertions before marking any finding `verified`.

## Script Usage (`audit_claims.py`)

Pure Python 3 standard library; runs on Windows, macOS, and Linux (invoke `scripts/audit_claims.py` relative to this skill directory):
- Extract facts & SHA-256 hashes from JSON/CSV files or directories: `scripts/audit_claims.py extract-facts eval_bench_a.json summary.csv --out outputs/<slug>-facts.json`
- Verify source artifacts have not drifted since `facts.json` was generated: `scripts/audit_claims.py verify-hashes outputs/<slug>-facts.json`
- Check `.tex` percentages and placeholders (role-filtered; `--include-bounds` and `--strict-sections-only` optional): `scripts/audit_claims.py check-tex papers/<slug>/main.tex --facts outputs/<slug>-facts.json --strict-sections-only`
- Strict-section scalar & table condition audit: `scripts/audit_claims.py check-tex papers/<slug>/main.tex --facts outputs/<slug>-facts.json --check-scalars --conditions-from-facts`
- Verify removed/added strings on disk: `scripts/audit_claims.py verify-edits papers/<slug>/main.tex --absent "[CITATION NEEDED]" --present "98.57"`

## Definition of Done

- `outputs/<slug>-facts.json` captures all ground-truth JSON/CSV artifacts and passes `verify-hashes`.
- `audit_claims.py check-tex` reports zero unresolved placeholders or unexplained numeric/condition mismatches (or unmatched external baseline values are explicitly cited).
- `outputs/<slug>-audit.md` documents claim-to-artifact mapping, code-vs-prose findings, and post-edit verification status.
