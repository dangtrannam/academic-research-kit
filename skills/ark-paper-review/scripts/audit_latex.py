#!/usr/bin/env python3
"""Venue-aware mechanical LaTeX and bibliography audit (report-only).

Pure Python 3 standard library (Windows, macOS, Linux).
"""
import argparse
import glob
import json
import os
import re
import sys
from pathlib import Path

COMMENT_RE = re.compile(r"(?<!\\)%.*$")
NUM_CITE_RE = re.compile(r"(.?)(\[\s*\d+(?:\s*[-,]\s*\d+)*\s*\])")
BARE_CITE_RE = re.compile(r"\\cite\*?\s*(?:\[[^\]]*\])*\s*\{")
AUTHOR_DATE_CITE_RE = re.compile(r"\\(?:textcite|parencite|footcite|autocite)\*?\s*(?:\[[^\]]*\])*\s*\{")
CITE_RE = re.compile(r"\\(?:[a-zA-Z]*[Cc]ite[a-zA-Z]*)\*?\s*(?:\[[^\]]*\])*\s*\{([^}]*)\}")
BIBITEM_RE = re.compile(r"\\bibitem\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
BIB_RESOURCE_RE = re.compile(r"\\(?:addbibresource|bibliography)\s*\{([^}]*)\}")
BIB_ENTRY_RE = re.compile(r"^\s*@(\w+)\s*\{\s*([^,\s}]+)")
BIB_SKIP_TYPES = {"comment", "string", "preamble", "control", "xdata", "ieeetranbstctl"}
T1_FONTENC_RE = re.compile(r"\\usepackage\[[^\]]*\bT1\b[^\]]*\]\{fontenc\}")
TABULAR_COL_SPEC_RE = re.compile(r"[<>]\{[^}]*\}")
LOG_OVERFULL_RE = re.compile(r"Overfull \\hbox \((\d+(?:\.\d+)?)pt too wide\)(.*)")
LOG_PAGES_RE = re.compile(r"Output written on .+?\((\d+)\s+pages?", re.IGNORECASE)
URL_CMD_RE = re.compile(r"\\url\{[^}]*\}")

MATH_ENV_RE = re.compile(
    r"\\(begin|end)\{(equation|align|gather|multline|displaymath|math|eqnarray)\*?\}"
)
ENV_TAG_RE = re.compile(r"\\(begin|end)\{([^}]+)\}")
LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
REF_RE = re.compile(r"\\(?:eq|c|C|auto|page)?ref\*?\{([^}]+)\}")
PLACEHOLDER_RE = re.compile(r"(\[CITATION\s+NEEDED\]|\bTODO\b|\bTBD\b|\bPLACEHOLDER\b)", re.IGNORECASE)
THINK_TAG_RE = re.compile(r"<\s*/?\s*think\s*>", re.IGNORECASE)
AGENT_TRACE_LINE_RE = re.compile(r"^\s*(?:%\s*)?\[(?:thinking|plan|tool|acpx|client|done)\]", re.IGNORECASE)
EM_DASH_RE = re.compile(r"(?<!-)---(?!-)|\u2014|\\textemdash\b")
BOILERPLATE_PATTERNS = (
    (re.compile(r"\[\s*(?:INSERT|TODO|PLACEHOLDER)\b[^\]]*\]", re.IGNORECASE), "template bracket placeholder"),
    (re.compile(r"\blorem\s+ipsum\b", re.IGNORECASE), "'lorem ipsum' placeholder prose"),
    (
        re.compile(
            r"\bthis\s+section\s+will\s+(?:describe|discuss|present|outline|detail|cover|explain)\b",
            re.IGNORECASE,
        ),
        "template boilerplate ('this section will ...')",
    ),
    (
        re.compile(
            r"\byour\s+(?:abstract|introduction|method|methodology|results|discussion|conclusion|text|content)\s+goes\s+here\b",
            re.IGNORECASE,
        ),
        "template boilerplate ('your ... goes here')",
    ),
    (re.compile(r"\badd\s+your\s+content\s+here\b", re.IGNORECASE), "template boilerplate ('add your content here')"),
    (
        re.compile(r"\breplace\s+this\s+(?:text|section|paragraph|placeholder)\b", re.IGNORECASE),
        "template boilerplate ('replace this ...')",
    ),
)
INCLUDEGRAPHICS_RE = re.compile(r"\\includegraphics\*?\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}")
GRAPHICSPATH_RE = re.compile(r"\\graphicspath\s*\{")
SECTION_CMD_START_RE = re.compile(r"\\(?:section|subsection|paragraph)\*?\s*(?:\[[^\]]*\])?\s*\{")
INPUT_INCLUDE_RE = re.compile(r"\\(?:input|include)\s*\{([^}]+)\}")
BRACKET_PLACEHOLDER_SPAN_RE = re.compile(r"\[\s*(?:INSERT|TODO|PLACEHOLDER)\b[^\]]*\]", re.IGNORECASE)
FIGURE_EXTENSIONS = (".pdf", ".png", ".jpg", ".jpeg", ".eps")

SAFE_ARG_CMDS = re.compile(
    r"\\(?:label|ref|eqref|cref|Cref|autoref|pageref|bibitem|includegraphics|url|texttt|path|"
    r"bibliography|addbibresource|input|include|DeclareUnicodeCharacter|"
    r"[a-zA-Z]*[Cc]ite[a-zA-Z]*)\*?\s*(?:\[[^\]]*\])*\s*\{[^}]*\}"
)
HREF_RE = re.compile(r"\\href\{[^}]*\}\{[^}]*\}")
VERB_RE = re.compile(r"\\verb\*?(.)(?:.*?)\1")
INLINE_MATH_RE = re.compile(r"\\\([^)]*\\\)|\\\[[^\]]*\\\]|\$\$[^$]*\$\$|\$[^$\n]*\$")


def _configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def gather_tex(paths):
    """Expand files/directories into a deduplicated list of .tex files."""
    files = []
    for p in paths:
        if os.path.isdir(p):
            files.extend(glob.glob(os.path.join(p, "**", "*.tex"), recursive=True))
        elif p.endswith(".tex"):
            files.append(p)
    seen, out = set(), []
    for f in files:
        norm = os.path.normpath(f)
        if norm not in seen:
            seen.add(norm)
            out.append(norm)
    return out


def read_lines(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.readlines()


def strip_comments_preserve_lines(lines):
    """Strip LaTeX % comments line by line while preserving exact line offsets."""
    cleaned = [COMMENT_RE.sub("", ln.rstrip("\r\n")) for ln in lines]
    return "\n".join(cleaned), cleaned


def flag(results, path, lineno, pillar, message, snippet="", severity="warning"):
    results.append(
        {
            "file": path,
            "line": lineno,
            "pillar": pillar,
            "severity": severity,
            "message": message,
            "snippet": snippet.strip()[:160],
        }
    )


def match_brace(text, open_pos):
    depth, i = 0, open_pos
    while i < len(text):
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[open_pos + 1 : i], i
        i += 1
    return text[open_pos + 1 :], len(text)


def _line_of_pos(lines, pos):
    offsets, acc = [], 0
    for ln in lines:
        offsets.append(acc)
        acc += len(ln) + 1
    lo, hi = 0, len(offsets) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if offsets[mid] <= pos:
            lo = mid
        else:
            hi = mid - 1
    return lo + 1


def _math_lines(lines):
    out, depth = set(), 0
    for i, line in enumerate(lines, 1):
        for m in MATH_ENV_RE.finditer(line):
            depth += 1 if m.group(1) == "begin" else -1
            depth = max(0, depth)
        if depth > 0:
            out.add(i)
    return out


def check_captions(clean_text, path, clean_lines, results, min_words=15):
    for m in re.finditer(r"\\caption\s*(?:\[[^\]]*\])?\s*\{", clean_text):
        brace = m.end() - 1
        content, _ = match_brace(clean_text, brace)
        words = len(re.findall(r"\w+", re.sub(r"\\[a-zA-Z]+|[{}]", " ", content)))
        if words < min_words:
            flag(
                results,
                path,
                _line_of_pos(clean_lines, m.start()),
                "captions",
                f"Caption only ~{words} words - Standalone Rule wants 2-4 explanatory sentences",
                content,
            )


def check_equations(clean_text, path, clean_lines, results):
    env = re.compile(r"\\end\{(equation|align|gather|multline)\*?\}")
    lead = re.compile(r"(?i)^\W*(where|here|with|in which|let)\b")
    defines = re.compile(r"(?i)\b(denote|represent|is the|are the|defined as|refers? to|corresponds? to)\b")
    for m in env.finditer(clean_text):
        tail = clean_text[m.end() : m.end() + 240]
        tail_plain = re.sub(r"\s+", " ", tail).strip()
        if not (lead.match(tail_plain) or defines.search(tail_plain[:180])):
            flag(
                results,
                path,
                _line_of_pos(clean_lines, m.start()),
                "equations",
                "No symbol definition ('where/here/... denote/represent') right after equation",
                tail_plain[:120] or "<end of text>",
            )


def check_headings(clean_text, path, clean_lines, results):
    levels = {"chapter": 0, "section": 1, "subsection": 2, "subsubsection": 3}
    pat = re.compile(r"\\(chapter|section|subsection|subsubsection)\b\s*\*?\s*\{")
    prev = None
    for i, line in enumerate(clean_lines, 1):
        m = pat.search(line)
        if not m:
            continue
        lvl = levels[m.group(1)]
        title, _ = match_brace(line, m.end() - 1)
        if prev is not None and lvl > prev + 1:
            flag(
                results,
                path,
                i,
                "headings",
                f"Heading level jumps {prev}->{lvl} (skips a level) at '{title.strip()}'",
                line,
            )
        prev = lvl


def _mask_safe_underscore_spans(line):
    masked = line.replace(r"\$", "  ").replace(r"\_", "  ")
    masked = VERB_RE.sub(" ", masked)
    masked = HREF_RE.sub(" ", masked)
    masked = SAFE_ARG_CMDS.sub(" ", masked)
    masked = INLINE_MATH_RE.sub(" ", masked)
    return masked


def _mask_percent_safe_spans(line):
    masked = VERB_RE.sub(lambda m: " " * len(m.group(0)), line)
    masked = HREF_RE.sub(lambda m: " " * len(m.group(0)), masked)
    masked = URL_CMD_RE.sub(lambda m: " " * len(m.group(0)), masked)
    return masked


def check_latex_syntax_file(
    clean_lines,
    path,
    results,
    all_labels,
    label_counts,
    raw_lines=None,
    has_t1_fontenc=False,
    skip_bracket_placeholders=False,
):
    math_lines = _math_lines(clean_lines)
    env_stack = []
    in_bracket_math = False

    for i, line in enumerate(clean_lines, 1):
        if raw_lines is not None and i - 1 < len(raw_lines):
            raw_line = raw_lines[i - 1].rstrip("\r\n")
            masked_raw = _mask_percent_safe_spans(raw_line)
            pm_pct = re.search(r"(?<!\\)%", masked_raw)
            if pm_pct and pm_pct.start() > 0 and masked_raw[pm_pct.start() - 1].isdigit():
                flag(
                    results,
                    path,
                    i,
                    "latex-syntax",
                    "Possible unescaped '%' after digit silently comments out text/newline (use '\\%')",
                    raw_line,
                    severity="error",
                )

        placeholder_scan_line = (
            BRACKET_PLACEHOLDER_SPAN_RE.sub(" ", line) if skip_bracket_placeholders else line
        )
        for pm in PLACEHOLDER_RE.finditer(placeholder_scan_line):
            flag(
                results,
                path,
                i,
                "latex-syntax",
                f"Unresolved placeholder marker '{pm.group(1)}'",
                line,
                severity="error",
            )

        for em in ENV_TAG_RE.finditer(line):
            kind, env = em.group(1), em.group(2).strip()
            if kind == "begin":
                env_stack.append((env, i))
            else:
                if not env_stack:
                    flag(
                        results,
                        path,
                        i,
                        "latex-syntax",
                        f"Unexpected \\end{{{env}}} with no matching \\begin",
                        line,
                        severity="error",
                    )
                elif env_stack[-1][0] != env:
                    open_env, open_line = env_stack.pop()
                    flag(
                        results,
                        path,
                        i,
                        "latex-syntax",
                        f"Mismatched \\end{{{env}}} (expected \\end{{{open_env}}} from line {open_line})",
                        line,
                        severity="error",
                    )
                else:
                    env_stack.pop()

        for lm in LABEL_RE.finditer(line):
            lbl = lm.group(1).strip()
            if label_counts.get(lbl, 0) > 1:
                flag(
                    results,
                    path,
                    i,
                    "latex-syntax",
                    f"Duplicate \\label{{{lbl}}} across scanned files",
                    line,
                    severity="error",
                )

        for rm in REF_RE.finditer(line):
            for target in (t.strip() for t in rm.group(1).split(",")):
                if target and target not in all_labels:
                    flag(
                        results,
                        path,
                        i,
                        "latex-syntax",
                        f"Undefined reference '{target}' - no matching \\label found",
                        line,
                        severity="error",
                    )

        if r"\[" in line and r"\]" not in line:
            in_bracket_math = True
        if not (i in math_lines or in_bracket_math):
            masked = _mask_safe_underscore_spans(line)
            if "_" in masked:
                flag(
                    results,
                    path,
                    i,
                    "latex-syntax",
                    "Possible unescaped '_' outside math/command arguments (use '\\_')",
                    line,
                )
            if not has_t1_fontenc:
                ang_masked = masked.replace(r"\<", "  ").replace(r"\>", "  ")
                ang_masked = TABULAR_COL_SPEC_RE.sub(" ", ang_masked)
                if "<" in ang_masked or ">" in ang_masked:
                    flag(
                        results,
                        path,
                        i,
                        "latex-syntax",
                        "Raw '<' or '>' outside math mode renders as inverted punctuation under default OT1 encoding (use '$<$'/'$>$' or T1 fontenc)",
                        line,
                    )
        if r"\]" in line:
            in_bracket_math = False

    for env, open_line in env_stack:
        flag(
            results,
            path,
            open_line,
            "latex-syntax",
            f"Unclosed \\begin{{{env}}} opened at line {open_line}",
            "",
            severity="error",
        )


def _common_root(paths):
    dirs = []
    for p in paths:
        ap = os.path.abspath(p)
        dirs.append(ap if os.path.isdir(ap) else os.path.dirname(ap))
    try:
        return os.path.commonpath(dirs) if dirs else os.getcwd()
    except ValueError:
        return dirs[0] if dirs else os.getcwd()


def find_bib_context(paths, bib_override):
    root = _common_root(paths)
    declared, main_dir, search = [], None, root
    for _ in range(4):
        for tex in glob.glob(os.path.join(search, "*.tex")):
            txt, _ = strip_comments_preserve_lines(read_lines(tex))
            for m in BIB_RESOURCE_RE.finditer(txt):
                for tok in (t.strip() for t in m.group(1).split(",")):
                    if tok:
                        declared.append((os.path.dirname(tex), tok))
                        main_dir = os.path.dirname(tex)
        if declared:
            break
        parent = os.path.dirname(search)
        if parent == search:
            break
        search = parent

    tex_root = main_dir or root
    if bib_override:
        bibs = [os.path.abspath(b) for b in bib_override]
    else:
        bibs = []
        for base, tok in declared:
            cand = tok if tok.endswith(".bib") else tok + ".bib"
            cand = os.path.normpath(os.path.join(base, cand))
            if os.path.isfile(cand):
                bibs.append(cand)
        if not bibs:
            bibs = [
                os.path.abspath(b)
                for b in glob.glob(os.path.join(tex_root, "**", "*.bib"), recursive=True)
                if not b.endswith("-blx.bib")
            ]
    return tex_root, list(dict.fromkeys(bibs))


def parse_bib(bibpath):
    defined = {}
    for i, raw in enumerate(read_lines(bibpath), 1):
        m = BIB_ENTRY_RE.match(raw)
        if m and m.group(1).lower() not in BIB_SKIP_TYPES:
            defined[m.group(2)] = (bibpath, i)
    return defined


def check_citations(files, paths, results, venue="ieee", bib_override=None):
    tex_root, bibs = find_bib_context(paths, bib_override)
    scan_files = list(files)
    for root_tex in sorted(glob.glob(os.path.join(tex_root, "**", "*.tex"), recursive=True)):
        norm = os.path.normpath(root_tex)
        if norm not in scan_files:
            scan_files.append(norm)

    cited = {}
    nocite_star = False
    bibitems = {}
    uses_biblatex = False

    for tex in scan_files:
        clean_text, clean_lines = strip_comments_preserve_lines(read_lines(tex))
        if re.search(r"\\usepackage(?:\[[^\]]*\])?\{biblatex\}", clean_text):
            uses_biblatex = True

        math_lines = _math_lines(clean_lines)
        for i, line in enumerate(clean_lines, 1):
            for bm in BIBITEM_RE.finditer(line):
                for key in (k.strip() for k in bm.group(1).split(",")):
                    if key:
                        bibitems.setdefault(key, (tex, i))

            for cm in CITE_RE.finditer(line):
                if re.match(r"\\bstctlcite\b", line[cm.start() :]):
                    continue
                for key in (k.strip() for k in cm.group(1).split(",")):
                    if not key:
                        continue
                    if key == "*":
                        nocite_star = True
                        continue
                    cited.setdefault(key, (tex, i))

            if venue in ("thesis", "ml-conf") and i not in math_lines:
                stripped = INLINE_MATH_RE.sub("", line)
                for nm in NUM_CITE_RE.finditer(stripped):
                    prev = nm.group(1)
                    if prev in ("}", "]", "\\") or prev.isalpha():
                        continue
                    flag(
                        results,
                        tex,
                        i,
                        "citations",
                        f"Numbered citation '{nm.group(2)}' - use \\cite / Author-Date commands instead",
                        line,
                    )

            if venue == "thesis" and BARE_CITE_RE.search(line):
                flag(
                    results,
                    tex,
                    i,
                    "citations",
                    "Bare \\cite{} under thesis mode - prefer \\textcite or \\parencite",
                    line,
                )
            elif venue == "ieee" and not uses_biblatex and AUTHOR_DATE_CITE_RE.search(line):
                flag(
                    results,
                    tex,
                    i,
                    "citations",
                    "biblatex Author-Date command used under IEEEtran without \\usepackage{biblatex}",
                    line,
                    severity="error",
                )

    defined = {}
    for b in bibs:
        defined.update(parse_bib(b))
    defined.update(bibitems)

    if bibitems and not bibs and venue == "ieee":
        first_file, first_line = next(iter(bibitems.values()))
        flag(
            results,
            first_file,
            first_line,
            "citations",
            f"Manual \\bibitem block ({len(bibitems)} entries) detected; consider migrating to a .bib file + \\bibliographystyle{{IEEEtran}}",
            "",
            severity="info",
        )

    if not defined and cited:
        flag(
            results,
            tex_root,
            0,
            "citations",
            "No .bib file or \\bibitem entries found to resolve cited keys",
            "",
        )
        return

    dk, ck = set(defined), set(cited)
    for key in sorted(ck - dk):
        f, ln = cited[key]
        ci = [d for d in dk if d.lower() == key.lower()]
        hint = f" (case mismatch? defined '{ci[0]}')" if ci else ""
        flag(
            results,
            f,
            ln,
            "citations",
            f"Undefined citation '{key}' - missing from .bib and \\bibitem{hint}",
            "",
            severity="error",
        )

    if not nocite_star:
        for key in sorted(dk - ck):
            f, ln = defined[key]
            flag(
                results,
                f,
                ln,
                "citations",
                f"Unused bibliography entry '{key}' - defined but never cited",
                "",
            )


BLG_BIBER_RE = re.compile(r">\s*(WARN|WARNING|ERROR|FATAL)\s*-\s*(.*)$")
BLG_BIBTEX_RE = re.compile(r"^(?:Warning--|I found no\b|Repeated entry|.*error message)", re.IGNORECASE)
LOG_CITE_RE = re.compile(r"(?:Citation|Reference)\s+.*undefined", re.IGNORECASE)
LOG_UNDEF_RE = re.compile(r"There were undefined references", re.IGNORECASE)
LOG_MULTI_RE = re.compile(r"multiply[- ]defined", re.IGNORECASE)
LOG_PKG_RE = re.compile(r"^Package (biblatex|natbib|biber|cite) Warning:\s*(.*)", re.IGNORECASE)


def find_logs(paths, override):
    if override:
        return [os.path.abspath(x) for x in override if os.path.isfile(x)]
    logs = []
    explicit_tex_count = 0
    for p in paths:
        ap = os.path.abspath(p)
        if os.path.isfile(ap) and ap.endswith(".tex"):
            explicit_tex_count += 1
            stem = ap[:-4]
            for ext in (".blg", ".log"):
                if os.path.isfile(stem + ext):
                    logs.append(stem + ext)
        elif os.path.isdir(ap):
            dir_candidates = []
            for ext in ("*.blg", "*.log"):
                dir_candidates.extend(glob.glob(os.path.join(ap, "**", ext), recursive=True))
            matched_to_tex = [
                c for c in dir_candidates if os.path.isfile(os.path.splitext(c)[0] + ".tex")
            ]
            logs.extend(matched_to_tex if matched_to_tex else dir_candidates)

    if explicit_tex_count > 0 and not logs:
        tex_root, _ = find_bib_context(paths, None)
        for root_tex in sorted(glob.glob(os.path.join(tex_root, "*.tex"))):
            stem = root_tex[:-4]
            for ext in (".blg", ".log"):
                if os.path.isfile(stem + ext):
                    logs.append(stem + ext)

    return list(dict.fromkeys(os.path.abspath(x) for x in logs))


DISPLAY_MATH_BLOCK_RE = re.compile(
    r"\\begin\{(?:equation|align|gather|multline|displaymath|math|eqnarray)\*?\}.*?"
    r"\\end\{(?:equation|align|gather|multline|displaymath|math|eqnarray)\*?\}",
    re.DOTALL,
)
BIB_END_SPLIT_RE = re.compile(
    r"\\(?:begin\{thebibliography\}|bibliography\s*\{|printbibliography\b|end\{document\})"
)


def extract_body_prose_tokens(tex_text):
    """Extract normalized lowercase word tokens from post-\\maketitle manuscript body."""
    clean_text, _ = strip_comments_preserve_lines(tex_text.splitlines())
    maketitle_idx = clean_text.find(r"\maketitle")
    if maketitle_idx != -1:
        body = clean_text[maketitle_idx + len(r"\maketitle") :]
    else:
        doc_idx = clean_text.find(r"\begin{document}")
        body = clean_text[doc_idx + len(r"\begin{document}") :] if doc_idx != -1 else clean_text

    end_match = BIB_END_SPLIT_RE.search(body)
    if end_match:
        body = body[: end_match.start()]

    body = DISPLAY_MATH_BLOCK_RE.sub(" ", body)
    body = VERB_RE.sub(" ", body)
    body = SAFE_ARG_CMDS.sub(" ", body)
    body = HREF_RE.sub(" ", body)
    body = INLINE_MATH_RE.sub(" ", body)
    body = re.sub(r"\\[a-zA-Z@]+\*?", " ", body)
    return re.findall(r"[a-z0-9]+", body.lower())


def check_overlap(files, against_paths, results, ngram=7, max_shared=0):
    """Flag shared post-\\maketitle n-grams against one or more prior .tex files."""
    if ngram < 2:
        raise ValueError(f"--ngram must be >= 2, got {ngram}")
    prior_files = gather_tex(against_paths)
    if not prior_files:
        raise FileNotFoundError("No prior .tex files found for --against.")

    prior_ngrams = {}
    for pf in prior_files:
        ptoks = extract_body_prose_tokens(Path(pf).read_text(encoding="utf-8", errors="replace"))
        for i in range(max(0, len(ptoks) - ngram + 1)):
            gram = tuple(ptoks[i : i + ngram])
            prior_ngrams.setdefault(gram, pf)

    for f in files:
        if any(os.path.abspath(f) == os.path.abspath(pf) for pf in prior_files):
            continue
        toks = extract_body_prose_tokens(Path(f).read_text(encoding="utf-8", errors="replace"))
        hits = []
        seen_grams = set()
        for i in range(max(0, len(toks) - ngram + 1)):
            gram = tuple(toks[i : i + ngram])
            if gram in prior_ngrams and gram not in seen_grams:
                seen_grams.add(gram)
                hits.append((" ".join(gram), prior_ngrams[gram]))
        if len(hits) > max_shared:
            samples = "; ".join(f"'{phrase}'" for phrase, _ in hits[:3])
            flag(
                results,
                f,
                1,
                "overlap",
                f"Found {len(hits)} shared {ngram}-gram(s) with prior work (max allowed {max_shared}): {samples}",
                samples,
                severity="error",
            )


def check_logs(
    paths, results, log_override=None, explicit=False, max_overfull_pt=10.0, max_pages=None
):
    logs = find_logs(paths, log_override)
    if not logs:
        if explicit:
            flag(
                results,
                _common_root(paths),
                0,
                "logs",
                "No .blg/.log build logs found - compile TeX/BibTeX first or pass --log",
                "",
            )
        return

    for lg in logs:
        is_blg = lg.lower().endswith(".blg")
        output_overfull_count = 0
        for i, raw in enumerate(read_lines(lg), 1):
            line = raw.rstrip("\r\n")
            if is_blg:
                mb = BLG_BIBER_RE.search(line)
                if mb:
                    flag(results, lg, i, "logs", f"biber {mb.group(1)}: {mb.group(2).strip()[:140]}")
                elif BLG_BIBTEX_RE.search(line):
                    flag(results, lg, i, "logs", f"bibtex: {line.strip()[:140]}")
            elif LOG_CITE_RE.search(line) or LOG_UNDEF_RE.search(line) or LOG_MULTI_RE.search(line):
                flag(results, lg, i, "logs", f"LaTeX: {line.strip()[:140]}")
            else:
                mo = LOG_OVERFULL_RE.search(line)
                if mo and float(mo.group(1)) >= max_overfull_pt:
                    width = mo.group(1)
                    tail = mo.group(2).strip()[:100]
                    if r"while \output is active" in tail:
                        output_overfull_count += 1
                        continue
                    flag(
                        results,
                        lg,
                        i,
                        "logs",
                        f"Overfull \\hbox ({width}pt too wide, threshold {max_overfull_pt:g}pt) {tail}".strip(),
                    )
                    continue
                mpage = LOG_PAGES_RE.search(line)
                if mpage and max_pages is not None and int(mpage.group(1)) > max_pages:
                    pages = int(mpage.group(1))
                    flag(
                        results,
                        lg,
                        i,
                        "logs",
                        f"Compiled PDF has {pages} pages, exceeding --max-pages {max_pages}",
                        severity="error",
                    )
                    continue
                mp = LOG_PKG_RE.match(line)
                if mp:
                    flag(results, lg, i, "logs", f"{mp.group(1)} warning: {mp.group(2).strip()[:140]}")
        if output_overfull_count:
            flag(
                results,
                lg,
                0,
                "logs",
                f"Grouped {output_overfull_count} class-level \\output Overfull \\hbox notice(s) >= {max_overfull_pt:g}pt (e.g., ieeeaccess banner rule)",
                severity="info",
            )


def check_hygiene(parsed, results):
    """Flag leaked LLM reasoning/agent trace tags and template boilerplate phrases."""
    for path, (_, clean_lines, raw_lines) in parsed.items():
        for lineno, raw_line in enumerate(raw_lines, 1):
            raw_stripped = raw_line.rstrip("\r\n")
            m_think = THINK_TAG_RE.search(raw_stripped)
            if m_think:
                flag(
                    results,
                    path,
                    lineno,
                    "hygiene",
                    f"Leaked reasoning tag '{m_think.group(0)}' in manuscript",
                    raw_stripped,
                    severity="error",
                )
            m_trace = AGENT_TRACE_LINE_RE.search(raw_stripped)
            if m_trace:
                flag(
                    results,
                    path,
                    lineno,
                    "hygiene",
                    f"Leaked agent trace marker '{m_trace.group(0).strip()}' at start of line",
                    raw_stripped,
                    severity="error",
                )

        math_lines = _math_lines(clean_lines)
        for lineno, line in enumerate(clean_lines, 1):
            for rx, label in BOILERPLATE_PATTERNS:
                m_bp = rx.search(line)
                if m_bp:
                    flag(
                        results,
                        path,
                        lineno,
                        "hygiene",
                        f"Unremoved {label}: '{m_bp.group(0)}'",
                        line,
                        severity="error",
                    )
            if lineno not in math_lines:
                masked_line = _mask_percent_safe_spans(line)
                if EM_DASH_RE.search(masked_line):
                    flag(
                        results,
                        path,
                        lineno,
                        "hygiene",
                        "Em-dash ('---' / '—') in manuscript prose or table cell; prefer commas/colons/parentheses in prose and '-' in tables",
                        line,
                        severity="warning",
                    )


def _extract_graphicspaths(clean_text):
    dirs = []
    for m in GRAPHICSPATH_RE.finditer(clean_text):
        inner, _ = match_brace(clean_text, m.end() - 1)
        for sub_dir in re.findall(r"\{([^}]+)\}", inner):
            cleaned = sub_dir.strip()
            if cleaned:
                dirs.append(cleaned)
    return dirs


def check_assets(parsed, paths, results):
    """Verify every \\includegraphics target resolves to an existing file on disk."""
    common_root = _common_root(paths)
    global_gpaths = [
        gp
        for clean_text, _, _ in parsed.values()
        for gp in _extract_graphicspaths(clean_text)
    ]

    for path, (_, clean_lines, _) in parsed.items():
        tex_dir = os.path.dirname(os.path.abspath(path))
        dir_candidates = [tex_dir, common_root] + [
            gp if os.path.isabs(gp) else os.path.normpath(os.path.join(base, gp))
            for gp in global_gpaths
            for base in (tex_dir, common_root)
        ]
        search_dirs = list(dict.fromkeys(dir_candidates))

        for lineno, line in enumerate(clean_lines, 1):
            for m in INCLUDEGRAPHICS_RE.finditer(line):
                target = m.group(1).strip()
                if not target or "\\" in target or "#" in target:
                    continue
                _, ext = os.path.splitext(target)
                rel_candidates = [target] if ext else [target] + [target + e for e in FIGURE_EXTENSIONS]
                if os.path.isabs(target):
                    resolved = any(os.path.isfile(c) for c in rel_candidates)
                else:
                    resolved = any(
                        os.path.isfile(os.path.join(sdir, c))
                        for sdir in search_dirs
                        for c in rel_candidates
                    )
                if not resolved:
                    flag(
                        results,
                        path,
                        lineno,
                        "assets",
                        f"Missing figure asset '{target}' referenced by \\includegraphics",
                        line,
                        severity="error",
                    )


def _expand_section_parsed_files(parsed):
    """Expand parsed .tex map with any \\input / \\include targets referenced from scanned files."""
    expanded = dict(parsed)
    queue = list(parsed.keys())
    seen = {os.path.normpath(os.path.abspath(p)) for p in queue}
    while queue:
        cur = queue.pop(0)
        clean_text, _, _ = expanded[cur]
        base_dir = os.path.dirname(os.path.abspath(cur))
        for im in INPUT_INCLUDE_RE.finditer(clean_text):
            rel = im.group(1).strip()
            if not rel:
                continue
            cand = rel if rel.endswith(".tex") else f"{rel}.tex"
            full = os.path.normpath(cand if os.path.isabs(cand) else os.path.join(base_dir, cand))
            if full not in seen and os.path.isfile(full):
                seen.add(full)
                raw_lines = read_lines(full)
                c_text, c_lines = strip_comments_preserve_lines(raw_lines)
                expanded[full] = (c_text, c_lines, raw_lines)
                queue.append(full)
    return expanded


def check_sections(parsed, venue, results):
    """Check venue-required sections and abstract presence on full manuscripts."""
    all_parsed = _expand_section_parsed_files(parsed)
    doc_file = None
    doc_line = 1
    has_abstract = False
    headings = []

    for path, (clean_text, clean_lines, _) in all_parsed.items():
        if doc_file is None:
            for idx, ln in enumerate(clean_lines, 1):
                if r"\begin{document}" in ln:
                    doc_file = path
                    doc_line = idx
                    break
        if r"\begin{abstract}" in clean_text or re.search(r"\\abstract\s*\{", clean_text):
            has_abstract = True
        for sm in SECTION_CMD_START_RE.finditer(clean_text):
            raw_title, _ = match_brace(clean_text, sm.end() - 1)
            norm_h = re.sub(r"\\[a-zA-Z@]+\*?", " ", raw_title)
            norm_h = re.sub(r"[^a-z0-9]+", " ", norm_h.lower()).strip()
            if norm_h:
                headings.append(norm_h)

    if doc_file is None:
        return

    if venue in ("ieee", "ml-conf") and not has_abstract:
        flag(
            results,
            doc_file,
            doc_line,
            "sections",
            f"Missing \\begin{{abstract}} in {venue} manuscript",
            severity="warning",
        )

    if venue == "ml-conf":
        if not any("limitation" in h for h in headings):
            flag(
                results,
                doc_file,
                doc_line,
                "sections",
                "Missing 'Limitations' section/heading expected by ml-conf venue profile",
                severity="warning",
            )
        if not any(
            ("broader impact" in h or "ethic" in h or "societal impact" in h)
            for h in headings
        ):
            flag(
                results,
                doc_file,
                doc_line,
                "sections",
                "Missing 'Broader Impact' or 'Ethics' section/heading expected by ml-conf venue profile",
                severity="warning",
            )


PER_FILE_CHECKS = ("captions", "equations", "headings", "latex-syntax")


def run_audit(
    check,
    paths,
    venue="ieee",
    bib_override=None,
    log_override=None,
    max_overfull_pt=10.0,
    max_pages=None,
    against_paths=None,
    ngram=7,
    max_shared=0,
):
    files = gather_tex(paths)
    if not files:
        raise FileNotFoundError("No .tex files found in given paths.")
    if check == "overlap" and not against_paths:
        raise ValueError("Check 'overlap' requires --against <prior.tex>.")

    per_file = (
        PER_FILE_CHECKS
        if check == "all"
        else ((check,) if check in PER_FILE_CHECKS else ())
    )
    run_cites = check in ("all", "citations")
    run_logs = check in ("all", "logs")
    run_hygiene = check in ("all", "hygiene")
    run_assets = check in ("all", "assets")
    run_sections = check in ("all", "sections")
    run_overlap = check == "overlap" or (check == "all" and bool(against_paths))

    parsed = {}
    all_labels = set()
    label_counts = {}
    for f in files:
        raw_lines = read_lines(f)
        clean_text, clean_lines = strip_comments_preserve_lines(raw_lines)
        parsed[f] = (clean_text, clean_lines, raw_lines)
        for lm in LABEL_RE.finditer(clean_text):
            lbl = lm.group(1).strip()
            all_labels.add(lbl)
            label_counts[lbl] = label_counts.get(lbl, 0) + 1

    results = []
    for f in files:
        clean_text, clean_lines, raw_lines = parsed[f]
        has_t1_fontenc = bool(T1_FONTENC_RE.search(clean_text))
        if "captions" in per_file:
            check_captions(clean_text, f, clean_lines, results)
        if "equations" in per_file:
            check_equations(clean_text, f, clean_lines, results)
        if "headings" in per_file:
            check_headings(clean_text, f, clean_lines, results)
        if "latex-syntax" in per_file:
            check_latex_syntax_file(
                clean_lines,
                f,
                results,
                all_labels,
                label_counts,
                raw_lines=raw_lines,
                has_t1_fontenc=has_t1_fontenc,
                skip_bracket_placeholders=run_hygiene,
            )

    if run_hygiene:
        check_hygiene(parsed, results)
    if run_assets:
        check_assets(parsed, paths, results)
    if run_sections:
        check_sections(parsed, venue, results)
    if run_cites:
        check_citations(files, paths, results, venue=venue, bib_override=bib_override)
    if run_logs:
        check_logs(
            paths,
            results,
            log_override=log_override,
            explicit=(check == "logs"),
            max_overfull_pt=max_overfull_pt,
            max_pages=max_pages,
        )
    if run_overlap:
        check_overlap(files, against_paths, results, ngram=ngram, max_shared=max_shared)

    return {"files": files, "venue": venue, "flags": results}


def build_parser():
    ap = argparse.ArgumentParser(description="Venue-aware LaTeX & citation audit (report-only).")
    ap.add_argument(
        "check",
        choices=[
            "captions",
            "equations",
            "headings",
            "latex-syntax",
            "hygiene",
            "assets",
            "sections",
            "citations",
            "logs",
            "overlap",
            "all",
        ],
    )
    ap.add_argument("paths", nargs="+", help=".tex files or directories")
    ap.add_argument("--venue", choices=["ieee", "ml-conf", "thesis"], default="ieee")
    ap.add_argument("--bib", nargs="*", help="Explicit .bib file(s)")
    ap.add_argument("--log", nargs="*", help="Explicit .blg/.log file(s)")
    ap.add_argument(
        "--against",
        nargs="*",
        help="Prior .tex file(s) or directories for post-\\maketitle n-gram self-overlap check",
    )
    ap.add_argument(
        "--ngram",
        type=int,
        default=7,
        help="Word n-gram length for overlap check (default 7)",
    )
    ap.add_argument(
        "--max-shared",
        type=int,
        default=0,
        help="Maximum allowed shared n-grams before flagging an error (default 0)",
    )
    ap.add_argument(
        "--max-overfull-pt",
        type=float,
        default=10.0,
        help="Flag Overfull \\hbox warnings >= this width in pt (default 10.0)",
    )
    ap.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Flag compiled PDFs exceeding this page count",
    )
    ap.add_argument(
        "--fail-on-error",
        action="store_true",
        help="Exit with code 1 when any error-severity flag is present",
    )
    ap.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 when any flag (error, warning, or info) is present",
    )
    ap.add_argument("--json", action="store_true")
    return ap


def main(argv=None):
    _configure_stdio()
    args = build_parser().parse_args(argv)
    try:
        report = run_audit(
            args.check,
            args.paths,
            venue=args.venue,
            bib_override=args.bib,
            log_override=args.log,
            max_overfull_pt=args.max_overfull_pt,
            max_pages=args.max_pages,
            against_paths=args.against,
            ngram=args.ngram,
            max_shared=args.max_shared,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    flags = report["flags"]
    exit_code = 0
    if args.strict and flags:
        exit_code = 1
    elif args.fail_on_error and any(f["severity"] == "error" for f in flags):
        exit_code = 1

    if args.json:
        print(json.dumps(report, indent=2))
        return exit_code

    if not flags:
        print(f"OK - no {args.check} flags across {len(report['files'])} file(s) [venue={report['venue']}].")
        return 0

    by_pillar = {}
    for item in flags:
        by_pillar.setdefault(item["pillar"], []).append(item)
    for pillar in sorted(by_pillar):
        rows = by_pillar[pillar]
        print(f"\n== {pillar.upper()} ({len(rows)}) ==")
        for r in rows:
            sev = r["severity"].upper()
            print(f"  [{sev}] {r['file']}:{r['line']}  {r['message']}")
            if r["snippet"]:
                print(f"      | {r['snippet']}")
    print(
        f"\n{len(flags)} flag(s) across {len(report['files'])} file(s) [venue={report['venue']}]. Verify in context."
    )
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
