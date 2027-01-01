# Venue Profiles

Select one venue profile before drafting. Default for applied systems and engineering manuscripts is **`IEEEtran-conf`** with sectioning kept clean for a future journal extension.

| Profile | Document Class / Style | Typical Page Limit | Citation Engine | Author Voice & Blindness | Required Sections & Key Pitfalls |
|---|---|---|---|---|---|
| `IEEEtran-conf` | `\documentclass[conference]{IEEEtran}` | 6-8 pages (incl. refs or check CFP) | `\usepackage{cite}` + BibTeX `\bibliographystyle{IEEEtran}` | `"We"` (co-authored); check CFP for single vs double-blind | Convert any template manual `\bibitem` blocks to a `.bib` file. Use `@IEEEtranBSTCTL` (`bstctl.bib` + `\bstctlcite`) to control URL/`et al.` bibliography length without deleting `.bib` fields. Avoid `biblatex`/`\textcite`. |
| `IEEEtran-journal` | `\documentclass[journal]{IEEEtran}` | 10-14+ pages | `\usepackage{cite}` + BibTeX (`IEEEtran`) | `"We"`; usually single-blind at submission | Needs deeper per-dataset breakdowns, significance tests (`mcnemar`, `multi-seed`), and expanded related work. |
| `IEEEAccess` | `\documentclass{ieeeaccess}` | 12-16 pages | `\usepackage{cite}` + BibTeX (`IEEEtran`) | `"We"` (or `"I"` if single-author); single-blind | Use `algorithm` + `algorithmic` (avoid `algorithm2e`, which conflicts with `relsize`). Never nest `\texttt{}` or `$...$` inside `\textbf{}`. End with `IEEEbiography`/`IEEEbiographynophoto` and `\EOD`. Expect class-level `505pt` `\output` banner overfull notices in `.log`. |
| `Springer` | `llncs` or `sn-jnl` | 8-15 pages | `splncs04` or `sn-basic` BibTeX | `"We"`; check journal anonymity rules | Explicitly state ethics/data availability and hyperparameter reproducibility details. |
| `ML-conf` | NeurIPS / ICML / ICLR / AAAI `.sty` | 7-9 pages (main text) | `natbib` (`\citet` / `\citep`) | `"We"`; strict double-blind | **Mandatory** Limitations & Broader Impact / Ethics sections; unlimited appendices; check `.sty` conflicts. |

## Writing Craft Recommendations

- Prefer clear topic-stress sentence structure (Gopen & Swan), `booktabs` tables with `siunitx` decimal alignment, and vector PDF figures (e.g., Matplotlib with `science+ieee` styling or TikZ) matching the target column width.
- Never import venue-incompatible `.sty` files (such as NeurIPS styles inside an `IEEEtran` manuscript).
