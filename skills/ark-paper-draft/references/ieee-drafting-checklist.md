# IEEEtran Drafting & Quality Checklist

## 1. Five-Sentence Abstract Formula
1. **Achievement:** State the core result cleanly ("We show that a group-disjoint evaluation and lightweight inference protocol...").
2. **Hardness & Motivation:** Why existing approaches fail (single-dataset bias, heuristic brittleness, or hardware-heavy un-deployability).
3. **Method Summary:** Key pipeline stages with searchable technical terms.
4. **Evidence Scope:** Datasets, baselines, ablations, error taxonomy, and runtime latency checks.
5. **Headline Number:** Concrete delta over the named baseline (e.g., recall/precision gain at matching CPU deployment budget).

## 2. IEEEtran Applied-Systems Section Blueprint
1. **Introduction** (1-1.5 pp max) — problem stakes, baseline limitation, thesis, 3 crisp bulleted contributions.
2. **Related Work** — grouped by methodology (not paper-by-paper); end with the verified gap table/summary.
3. **Method** — preprocessing/feature extraction, model architecture/config, **group-disjoint leakage-prevention split protocol + pseudocode**, sampling/augmentation, hyperparameter search, and deployment export.
4. **Experimental Setup** — all datasets (explicit sample/group counts), hardware, evaluation protocol, confidence intervals.
5. **Results** — main cross-dataset table (`booktabs`), named baseline head-to-head, all ablations (including negative arms), measured model size and latency.
6. **Error Analysis** — root-cause breakdown + representative failure cases; honest edge-case discussion.
7. **Discussion & Threats to Validity** — why generalization holds, integration notes, small-N and dataset-bias limits.
8. **Conclusion & Future Work** — restate contribution (fresh wording), 2-3 concrete extensions.

## 3. Follow-Up Paper Self-Overlap Guardrails
- [ ] Cite the prior paper explicitly as prior work and named baseline.
- [ ] Reuse **zero** verbatim prose, sentences, or copied paragraphs from prior papers.
- [ ] Run `audit_latex.py overlap <main.tex> --against <prior.tex> --ngram 7 --fail-on-error` before marking zero verbatim reuse verified.
- [ ] Summarize the prior system in at most one concise paragraph.
- [ ] Keep out-of-scope infrastructure from prior work to at most one integration sentence.

## 4. LaTeX Quality Checklist (Verify After Every Pass)
- [ ] Math `$` delimiters balanced; variables defined right after display equations (`where ...`).
- [ ] Every `\begin{env}` matches `\end{env}`; no HTML tags inside `.tex`.
- [ ] Every `\ref` / `\cref` resolves to a unique `\label`; every `\cite` resolves to `.bib`.
- [ ] Underscores outside math mode and file/cite arguments are escaped (`\_`).
- [ ] Escape `%` after digits (`\%`) and put `<`/`>` in math mode (`$<$`, `$>$`) under default OT1 encoding.
- [ ] Table consistency: one model/configuration per row (never merge metrics from two arms into one row) and symmetric metric columns across datasets with class ratios disclosed.
- [ ] Punctuation hygiene: avoid em-dashes (`---` / `—`) in narrative paragraphs (use commas, colons, semicolons, or parentheses instead), and use a single `-` (not `---`) for missing/N/A cells in tables and charts.
- [ ] All figures use vector PDF (plots/diagrams) or high-DPI PNG (montages/frames) with standalone captions.
- [ ] Pre-handoff compile gate: full `pdflatex -> bibtex -> pdflatex -> pdflatex` exits clean, page count fits `venue-profiles.md`, no `Overfull \hbox >= 10 pt`, and figures/pages pass a visual inspection.
- [ ] Page budget trimmed via concise prose, `@IEEEtranBSTCTL` (`bstctl.bib` + `\bstctlcite` to suppress verbose URLs or force `et al.` without deleting `.bib` provenance), or appendix moves—never via smaller fonts or narrower margins.

## 5. Tri-Modal Figure Audit Checklist
- [ ] **1. Numerical match vs. `facts.json`:** Every plotted bar, curve endpoint, error bar/CI band, callout annotation, and axis range matches `outputs/<slug>-facts.json` (zero stale pre-rerun numbers).
- [ ] **2. Text, legend & caption fidelity:** Axes include explicit units (`ms`, `%`, `FP/h`, `MiB`), legend labels match manuscript condition/model names verbatim, acronyms are defined, and captions follow the 2–4 sentence standalone rule.
- [ ] **3. Visual publication quality:** Vector PDF for charts/diagrams or >= 300 DPI PNG for raster montages; legible >= 8 pt typography at target IEEE single/double-column width; colorblind-safe palette paired with distinct line styles or markers; zero clipped labels or overlapping annotations.
