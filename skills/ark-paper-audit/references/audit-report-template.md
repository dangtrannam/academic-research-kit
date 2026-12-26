# Claim-to-Artifact Audit Report Template

Save audit outputs to `outputs/<slug>-audit.md`.

```markdown
# Paper-Code Audit: <Paper Title / Slug>

- **Date:** YYYY-MM-DD
- **Manuscript / Draft:** `<path/to/main.tex>`
- **Codebase / Repository:** `<path or repo>`
- **Artifacts Inspected:** `<list of JSON / script paths>`
- **Overall Status:** VERIFIED | VERIFIED WITH NOTES | BLOCKED

## Claim-to-Artifact Reconciliation
| Claim / Metric | Manuscript Location | Manuscript Value | Ground-Truth Artifact & Key | Artifact Value | Status |
|---|---|---|---|---|---|
| Benchmark A Accuracy | Table 1 | 98.57% | `eval_bench_a.json` (`overall.accuracy`) | 0.985714 | `verified` |
| Random-split ablation | Section V-B | TBD | missing | -- | `blocked` |

## Code-vs-Prose Fidelity
- **Data splitting / leakage prevention:** <match or mismatch with exact script path and line numbers>
- **Model architecture & defaults:** <hyperparameters, window size, normalization>
- **Omissions & reproduction risks:** <missing seeds, hardware variance, unpinned deps>

## Post-Edit Verification Log
| Target File | Check Command | Absent / Present Assertions | Result |
|---|---|---|---|
| `papers/<slug>/main.tex` | `audit_claims.py verify-edits ...` | absent `TBD`, present `98.57` | `verified` |

## Sources
- `<local artifact paths, script paths, and repo URLs>`
```
