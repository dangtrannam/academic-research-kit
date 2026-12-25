# IEEEtran Drafting & Quality Checklist

## 1. Five-Sentence Abstract Formula
1. **Achievement:** State the core result cleanly ("We show that a subject-independent MediaPipe-to-ST-GCN protocol...").
2. **Hardness & Motivation:** Why existing approaches fail (single-dataset bias, rule brittleness, or GPU-heavy un-deployability).
3. **Method Summary:** Key pipeline stages with searchable technical terms.
4. **Evidence Scope:** Datasets, baselines, ablations, error taxonomy, and edge latency checks.
5. **Headline Number:** Concrete delta over the named baseline (e.g., recall/precision gain at matching CPU deployment budget).

## 2. IEEEtran Applied-Systems Section Blueprint
1. **Introduction** (1-1.5 pp max) — problem stakes, baseline limitation, thesis, 3 crisp bulleted contributions.
2. **Related Work** — grouped by methodology (not paper-by-paper); end with the verified gap table/summary.
3. **Method** — skeleton extraction, ST-GCN config, **series-based leakage-prevention split protocol + pseudocode**, sampling/augmentation, Optuna HPO, ONNX export.
4. **Experimental Setup** — all datasets (explicit video/subject counts), hardware, per-video evaluation protocol, Wilson CIs.
5. **Results** — main cross-dataset table (`booktabs`), named baseline head-to-head, all ablations (including negative arms), measured ONNX size/latency.
6. **Error Analysis** — root-cause breakdown + FN/FP montages; honest edge-case discussion.
7. **Discussion & Threats to Validity** — why generalization holds, integration notes, small-N and dataset-bias limits.
8. **Conclusion & Future Work** — restate contribution (fresh wording), 2-3 concrete extensions.

## 3. Follow-Up Paper Self-Overlap Guardrails (e.g., Paper 2 vs Paper 1)
- [ ] Cite Paper 1 explicitly as prior work and named baseline.
- [ ] Reuse **zero** verbatim prose, sentences, or copied paragraphs from Paper 1.
- [ ] Run `audit_latex.py overlap <main.tex> --against <prior.tex> --ngram 7 --fail-on-error` before marking zero verbatim reuse verified.
- [ ] Summarize the prior rule engine in at most one concise paragraph.
- [ ] Keep Paper 1's architecture/SLM/Redis details out of scope (at most one integration sentence).

## 4. LaTeX Quality Checklist (Verify After Every Pass)
- [ ] Math `$` delimiters balanced; variables defined right after display equations (`where ...`).
- [ ] Every `\begin{env}` matches `\end{env}`; no HTML tags inside `.tex`.
- [ ] Every `\ref` / `\cref` resolves to a unique `\label`; every `\cite` resolves to `.bib`.
- [ ] Underscores outside math mode and file/cite arguments are escaped (`\_`).
- [ ] Escape `%` after digits (`\%`) and put `<`/`>` in math mode (`$<$`, `$>$`) under default OT1 encoding.
- [ ] Table consistency: one model/configuration per row (never merge metrics from two arms into one row) and symmetric metric columns across datasets with class ratios disclosed.
- [ ] All figures use vector PDF (plots/diagrams) or high-DPI PNG (montages/frames) with standalone captions.
- [ ] Pre-handoff compile gate: full `pdflatex -> bibtex -> pdflatex -> pdflatex` exits clean, page count fits `venue-profiles.md`, no `Overfull \hbox >= 10 pt`, and figures/pages pass a visual inspection.
- [ ] Page budget trimmed via concise prose, `@IEEEtranBSTCTL` (`bstctl.bib` + `\bstctlcite` to suppress verbose URLs or force `et al.` without deleting `.bib` provenance), or appendix moves—never via smaller fonts or narrower margins.
