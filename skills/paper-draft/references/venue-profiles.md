# Venue Profiles

Select one venue profile before drafting. Default for `GAS_project` Paper 2 is **`IEEEtran-conf`** with sectioning kept clean for a future journal extension.

| Profile | Document Class / Style | Typical Page Limit | Citation Engine | Author Voice & Blindness | Required Sections & Key Pitfalls |
|---|---|---|---|---|---|
| `IEEEtran-conf` | `\documentclass[conference]{IEEEtran}` | 6-8 pages (incl. refs or check CFP) | `\usepackage{cite}` + BibTeX `\bibliographystyle{IEEEtran}` | `"We"` (co-authored); check CFP for single vs double-blind | Convert manual `\bibitem` blocks (as in `thesis_report/IEEE_template/conference_101719.tex`) to a `.bib` file. Use `@IEEEtranBSTCTL` (`bstctl.bib` + `\bstctlcite`) to control URL/`et al.` bibliography length without deleting `.bib` fields. Avoid `biblatex`/`\textcite`. |
| `IEEEtran-journal` | `\documentclass[journal]{IEEEtran}` or `IEEEAccess` | 10-14+ pages | `\usepackage{cite}` + BibTeX (`IEEEtran`) | `"We"`; usually single-blind at submission | Needs deeper per-dataset breakdowns, significance tests (`mcnemar`, `multi-seed`), and expanded related work. |
| `Springer` | `llncs` or `sn-jnl` | 8-15 pages | `splncs04` or `sn-basic` BibTeX | `"We"`; check journal anonymity rules | Explicitly state ethics/data availability and hyperparameter reproducibility details. |
| `ML-conf` | NeurIPS / ICML / ICLR / AAAI `.sty` | 7-9 pages (main text) | `natbib` (`\citet` / `\citep`) | `"We"`; strict double-blind | **Mandatory** Limitations & Broader Impact / Ethics sections; unlimited appendices; check `.sty` conflicts. |

## Deeper Writing Craft Reference

For general ML writing mechanics (Gopen & Swan sentence structure, `SciencePlots` `science+ieee` matplotlib recipes, TikZ templates, and `siunitx` decimal alignment), consult `.agents/skills/research-paper-writing/SKILL.md` without importing its NeurIPS-only `.sty` templates.
