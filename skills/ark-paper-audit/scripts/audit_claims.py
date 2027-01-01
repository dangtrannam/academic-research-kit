#!/usr/bin/env python3
"""Deterministic claim-to-artifact extraction, SHA-256 provenance, CSV ingestion, TeX reconciliation, and edit checks.

Pure Python 3 standard library (Windows, macOS, Linux).
"""
import argparse
import csv
import hashlib
import json
import math
import re
import sys
from pathlib import Path

COMMENT_RE = re.compile(r"(?<!\\)%.*$")
PLACEHOLDER_RE = re.compile(
    r"(\[CITATION\s+NEEDED\]|\bTODO\b|\bTBD\b|\bPLACEHOLDER\b|\?\?)",
    re.IGNORECASE,
)
PCT_RE = re.compile(r"(?<![A-Za-z0-9.])(\d{1,3}(?:\.\d+)?)\s*\\%|(?<![A-Za-z0-9.])(\d{1,3}(?:\.\d+)?)\s*%")
SPREAD_CTX_RE = re.compile(
    r"(?:\\pm|±|\+/-|\b(?:SD|SEM|IQR)\s*(?:=|:|of)?)\s*\$?\s*$"
)
SPREAD_LEAVES = {"std", "sem", "iqr"}
BOUND_LEAVES = {
    "ci95_lower",
    "ci95_upper",
    "ci95_margin",
    "lower_pct",
    "upper_pct",
    "q25",
    "q75",
    "min",
    "max",
}
SECTION_HEADING_RE = re.compile(
    r"\\(section|subsection|subsubsection)\*?\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}"
)
MD_HEADING_RE = re.compile(r"^\s*(#{1,4})\s+(.+?)\s*$")
STRICT_SECTION_RE = re.compile(
    r"\b(?:results?|experiments|experimental\s+results?|evaluations?|ablations?|quantitative)\b"
)
STRICT_SECTION_EXCLUDE_RE = re.compile(
    r"\b(?:experimental\s+(?:setup|settings?|design|protocols?)|experiment\s+setup)\b"
)
LENIENT_SECTION_RE = re.compile(
    r"\b(?:related\s+works?|prior\s+works?|literature|background|introduction|"
    r"methods?|methodology|experimental\s+(?:setup|settings?|design|protocols?)|"
    r"datasets?|preliminar(?:y|ies))\b"
)
TABLE_ENV_RE = re.compile(r"\\(begin|end)\{(table\*?|tabular\*?|tabularx)\}")
DISPLAY_MATH_ENV_RE = re.compile(
    r"\\(begin|end)\{(equation|align|gather|multline|displaymath|eqnarray)\*?\}"
)
NON_CLAIM_CMD_RE = re.compile(
    r"\\(?:cite[a-zA-Z]*|[a-zA-Z]*cite[a-zA-Z]*|label|[a-zA-Z]*ref|includegraphics|url|"
    r"bibliography|addbibresource|input|include|vspace|hspace|kern|multicolumn|multirow|"
    r"cmidrule|cline|rule|resizebox|scalebox|setlength|addtolength)\*?"
    r"(?:\([^)]*\))?(?:\[[^\]]*\])*(?:\{[^}]*\})*"
)
HREF_CMD_RE = re.compile(r"\\href\{[^}]*\}\{[^}]*\}")
TEX_DIM_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:\\(?:textwidth|columnwidth|linewidth|paperwidth|baselineskip)\b|"
    r"(?:pt|bp|mm|cm|em|ex|in)\b)"
)
STRUCTURAL_REF_RE = re.compile(
    r"\b(?:Section|Sec\.|Fig\.|Figure|Table|Tab\.|Eq\.|Equation|Algorithm|Alg\.|"
    r"Theorem|Lemma|Appendix|Line|Seed|Fold|Stage|Phase|Step|Run)s?\s*[#~]?\s*\d+(?:\.\d+)*",
    re.IGNORECASE,
)
SUB_SUP_NUM_RE = re.compile(r"[_^]\s*(?:\{[+-]?\d+(?:\.\d+)?\}|[+-]?\d+)")
SCI_NOTATION_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:\\times|\{\\times\})\s*10\^\{?[+-]?\d+\}?"
)
HYPHEN_ID_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9]*-\d+(?:\.\d+)?\b")
HEADER_CI_RE = re.compile(r"\b\d{2}\s*\\?%\s*CI\b", re.IGNORECASE)
SCALAR_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_.\\-])([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(?![A-Za-z0-9_.])"
)
UNESCAPED_AMP_RE = re.compile(r"(?<!\\)&")
ALLOWLIST_THRESHOLDS = frozenset({0.001, 0.01, 0.05, 0.1, 0.5, 0.8, 0.9, 0.95, 0.99, 1.0, 100.0})
CSV_ID_CANDIDATES = ("dataset", "condition", "model", "method", "arm", "name", "id", "split")


def _configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def _fact_role(key):
    leaf = str(key).rsplit(".", 1)[-1].lower()
    if leaf in SPREAD_LEAVES:
        return "spread"
    if leaf in BOUND_LEAVES:
        return "bound"
    return "primary"


def _add_fact(facts, source, category, key, value, pct=None):
    item = {
        "source": str(source),
        "category": category,
        "key": key,
        "role": _fact_role(key),
        "value": value,
    }
    if pct is not None:
        item["pct"] = float(pct)
    facts.append(item)


def _extract_evaluation_facts(data, source, facts):
    meta = data.get("metadata") or {}
    overall = data.get("overall") or {}
    dataset = meta.get("selected_dataset") or Path(source).stem
    prefix = f"eval.{dataset}"

    for field in ("accuracy", "precision", "recall", "f1_score"):
        val = overall.get(field)
        if isinstance(val, (int, float)):
            _add_fact(facts, source, "evaluation", f"{prefix}.{field}", float(val), pct=float(val) * 100.0)

    for field in ("total_samples", "fall_samples", "notfall_samples"):
        val = overall.get(field)
        if isinstance(val, (int, float)):
            _add_fact(facts, source, "evaluation", f"{prefix}.{field}", val)

    cm = overall.get("confusion_matrix")
    if isinstance(cm, list) and len(cm) == 2 and len(cm[0]) == 2 and len(cm[1]) == 2:
        tn, fp = int(cm[0][0]), int(cm[0][1])
        fn, tp = int(cm[1][0]), int(cm[1][1])
        _add_fact(facts, source, "evaluation", f"{prefix}.tn", tn)
        _add_fact(facts, source, "evaluation", f"{prefix}.fp", fp)
        _add_fact(facts, source, "evaluation", f"{prefix}.fn", fn)
        _add_fact(facts, source, "evaluation", f"{prefix}.tp", tp)

    for field in ("checkpoint", "window_size", "total_videos"):
        if field in meta and meta[field] is not None:
            _add_fact(facts, source, "evaluation", f"{prefix}.{field}", meta[field])


def _extract_optuna_facts(data, source, facts):
    bv = data.get("best_value")
    if isinstance(bv, (int, float)):
        pct = float(bv) * 100.0 if 0.0 <= float(bv) <= 1.0 else None
        _add_fact(facts, source, "optuna", "optuna.best_value", float(bv), pct=pct)
    for field in ("total_trials", "completed_trials", "pruned_trials"):
        if isinstance(data.get(field), (int, float)):
            _add_fact(facts, source, "optuna", f"optuna.{field}", data[field])
    for k, v in (data.get("best_params") or {}).items():
        if isinstance(v, (int, float, str, bool)):
            _add_fact(facts, source, "optuna", f"optuna.best_params.{k}", v)


def _extract_error_analysis_facts(data, source, facts):
    detailed = data.get("detailed_results") or []
    summary = data.get("summary") or {}
    if isinstance(detailed, list) and detailed:
        total_videos = len(detailed)
        _add_fact(facts, source, "error_analysis", "error.total_videos", total_videos)
        by_ds = {}
        for row in detailed:
            ds = str(row.get("dataset", "Unknown"))
            et = str(row.get("error_type", "Unknown"))
            bucket = by_ds.setdefault(ds, {"FP": 0, "FN": 0, "total": 0})
            bucket["total"] += 1
            if et in ("FP", "FN"):
                bucket[et] += 1
        for ds, counts in sorted(by_ds.items()):
            for k, v in counts.items():
                _add_fact(facts, source, "error_analysis", f"error.dataset.{ds}.{k}", v)
    else:
        total_videos = summary.get("total_errors") or 0

    for k in ("total_errors", "false_positives", "false_negatives"):
        if isinstance(summary.get(k), (int, float)):
            _add_fact(facts, source, "error_analysis", f"error.summary.{k}", summary[k])

    cats = data.get("category_breakdown") or {}
    denom = total_videos if total_videos else sum(v for v in cats.values() if isinstance(v, (int, float)))
    for cat, count in cats.items():
        if isinstance(count, (int, float)):
            pct = (float(count) / float(denom) * 100.0) if denom else None
            _add_fact(facts, source, "error_analysis", f"error.category.{cat}.count", count)
            if pct is not None:
                _add_fact(facts, source, "error_analysis", f"error.category.{cat}.pct", pct, pct=pct)


PROPORTION_KEYS = {
    "accuracy",
    "precision",
    "recall",
    "sensitivity",
    "specificity",
    "f1",
    "f1_score",
    "auroc",
    "auc",
    "bal_acc",
    "val_bal_acc",
    "balanced_accuracy",
    "proportion",
    "rate",
}
PERCENT_KEYS = {"pct", "lower_pct", "upper_pct", "percent", "percentage"}
STAT_SUMMARY_KEYS = {
    "mean",
    "median",
    "std",
    "sem",
    "iqr",
    "q25",
    "q75",
    "min",
    "max",
    "ci95_lower",
    "ci95_upper",
    "ci95_margin",
}


def _infer_leaf_pct(leaf_lower, float_val):
    if leaf_lower in PERCENT_KEYS or leaf_lower.endswith("_pct"):
        return float_val
    if leaf_lower in PROPORTION_KEYS and 0.0 <= float_val <= 1.0:
        return float_val * 100.0
    return None


def _walk_generic(obj, source, facts, prefix="", depth=0, max_depth=8):
    if not isinstance(obj, dict):
        return
    parent_has_proportion = any(seg.lower() in PROPORTION_KEYS for seg in prefix.split(".") if seg)
    parent_mean = obj.get("mean")
    parent_upper = obj.get("ci95_upper", 1.0)
    parent_is_unit_stat = (
        isinstance(parent_mean, (int, float))
        and not isinstance(parent_mean, bool)
        and 0.0 < float(parent_mean) <= 1.0
        and isinstance(parent_upper, (int, float))
        and not isinstance(parent_upper, bool)
        and float(parent_upper) <= 1.05
    )

    for k, v in obj.items():
        if v is None or isinstance(v, bool):
            continue
        key_path = f"{prefix}.{k}" if prefix else str(k)
        leaf_lower = str(k).lower()
        if isinstance(v, (int, float)):
            fv = float(v)
            pct = _infer_leaf_pct(leaf_lower, fv)
            if pct is None and leaf_lower in STAT_SUMMARY_KEYS and parent_has_proportion:
                if parent_is_unit_stat:
                    pct = fv * 100.0
                elif 0.0 <= fv <= 115.0:
                    pct = fv
            _add_fact(facts, source, "generic", key_path, v, pct=pct)
        elif isinstance(v, dict) and depth < max_depth:
            _walk_generic(v, source, facts, prefix=key_path, depth=depth + 1, max_depth=max_depth)


def _extract_generic_facts(data, source, facts):
    _walk_generic(data, source, facts, prefix="", depth=0, max_depth=8)


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve_recorded_path(raw_path, base_dir=None):
    normalized = str(raw_path).replace("\\", "/")
    candidates = [Path(raw_path), Path(normalized)]
    if base_dir is not None:
        base = Path(base_dir)
        if not Path(raw_path).is_absolute():
            candidates.append(base / Path(raw_path))
        if not Path(normalized).is_absolute():
            candidates.append(base / Path(normalized))
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def verify_fact_hashes(facts_payload, base_dir=None):
    """Verify SHA-256 checksums of source files recorded in a facts.json payload."""
    source_hashes = facts_payload.get("source_hashes") or {}
    ok = []
    modified = []
    missing = []
    for raw_path, expected in source_hashes.items():
        p = _resolve_recorded_path(raw_path, base_dir=base_dir)
        if p is None:
            missing.append(raw_path)
            continue
        actual = _sha256_file(p)
        if actual == expected:
            ok.append(raw_path)
        else:
            modified.append({"file": raw_path, "expected": expected, "actual": actual})

    report = {
        "has_hashes": bool(source_hashes),
        "passed": bool(source_hashes) and not modified and not missing,
        "ok": ok,
        "modified": modified,
        "missing": missing,
    }
    if not source_hashes:
        report["warning"] = "No source_hashes recorded in facts payload."
    return report


def _try_parse_number(raw_str):
    text = (raw_str or "").strip()
    if not text:
        return None
    if re.fullmatch(r"[+-]?\d+", text):
        return int(text)
    try:
        fv = float(text)
    except ValueError:
        return None
    if not math.isfinite(fv):
        return None
    return fv


def _extract_csv_facts(csv_path, facts):
    """Ingest numeric columns from a benchmark summary CSV into role-tagged facts."""
    stem = Path(csv_path).stem
    text = Path(csv_path).read_text(encoding="utf-8-sig", errors="replace")
    reader = csv.DictReader(text.splitlines())
    fieldnames = [fn for fn in (reader.fieldnames or []) if fn is not None]
    if not fieldnames:
        return

    id_col = None
    lower_map = {fn.strip().lower(): fn for fn in fieldnames}
    for cand in CSV_ID_CANDIDATES:
        if cand in lower_map:
            id_col = lower_map[cand]
            break

    rows = list(reader)
    if id_col is None and rows:
        for fn in fieldnames:
            sample_val = (rows[0].get(fn) or "").strip()
            if sample_val and _try_parse_number(sample_val) is None:
                id_col = fn
                break

    for idx, row in enumerate(rows):
        raw_id = (row.get(id_col) or "").strip() if id_col else ""
        row_id = re.sub(r"[^A-Za-z0-9_.-]+", "_", raw_id).strip("_") or f"row{idx}"
        for fn in fieldnames:
            if fn == id_col:
                continue
            num = _try_parse_number(row.get(fn))
            if num is None:
                continue
            col_clean = re.sub(r"\s+", "_", fn.strip())
            key_path = f"csv.{stem}.{row_id}.{col_clean}"
            pct = _infer_leaf_pct(col_clean.lower(), float(num))
            _add_fact(facts, csv_path, "csv", key_path, num, pct=pct)


def extract_facts_from_files(paths):
    """Collect JSON and CSV files (recursively for directories) and extract normalized facts."""
    artifact_files = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            found = list(p.rglob("*.json")) + list(p.rglob("*.csv"))
            artifact_files.extend(sorted(found, key=lambda x: str(x)))
        elif p.is_file():
            artifact_files.append(p)
        else:
            raise FileNotFoundError(f"Path not found: {p}")

    seen = set()
    unique_files = []
    for f in artifact_files:
        norm = str(f.resolve())
        if norm not in seen:
            seen.add(norm)
            unique_files.append(f)

    facts = []
    source_hashes = {}
    for af in unique_files:
        source_hashes[str(af)] = _sha256_file(af)
        if af.suffix.lower() == ".csv":
            _extract_csv_facts(af, facts)
            continue
        data = json.loads(af.read_text(encoding="utf-8", errors="replace"))
        if isinstance(data, dict) and isinstance(data.get("overall"), dict) and (
            "accuracy" in data["overall"] or "confusion_matrix" in data["overall"]
        ):
            _extract_evaluation_facts(data, af, facts)
        elif isinstance(data, dict) and "best_value" in data and "total_trials" in data:
            _extract_optuna_facts(data, af, facts)
        elif isinstance(data, dict) and ("detailed_results" in data or "category_breakdown" in data):
            _extract_error_analysis_facts(data, af, facts)
        else:
            _extract_generic_facts(data, af, facts)

    return {
        "generated_from": [str(f) for f in unique_files],
        "source_hashes": source_hashes,
        "facts": facts,
    }


def _clean_section_title(title):
    cleaned = re.sub(r"\\[a-zA-Z@]+\*?", " ", title or "")
    return re.sub(r"[^a-z0-9]+", " ", cleaned.lower()).strip()


def _is_strict_section_title(title):
    cleaned = _clean_section_title(title)
    if not cleaned or STRICT_SECTION_EXCLUDE_RE.search(cleaned):
        return False
    return bool(STRICT_SECTION_RE.search(cleaned))


def _is_explicitly_lenient_section(title):
    cleaned = _clean_section_title(title)
    return bool(cleaned and LENIENT_SECTION_RE.search(cleaned))


def _is_allowlisted_scalar(val, raw_str):
    stripped = raw_str.replace(",", "").lstrip("+-")
    if "." not in stripped:
        iv = abs(int(val))
        if 0 <= iv <= 10:
            return True
        if iv > 0 and (iv & (iv - 1)) == 0:
            return True
        if 1990 <= int(val) <= 2035:
            return True
    if round(abs(val), 6) in ALLOWLIST_THRESHOLDS:
        return True
    return False


def _mask_non_claim_latex(line):
    masked = HREF_CMD_RE.sub(" ", line)
    masked = NON_CLAIM_CMD_RE.sub(" ", masked)
    masked = SECTION_HEADING_RE.sub(" ", masked)
    masked = SCI_NOTATION_RE.sub(" ", masked)
    masked = PCT_RE.sub(" ", masked)
    masked = TEX_DIM_RE.sub(" ", masked)
    masked = STRUCTURAL_REF_RE.sub(" ", masked)
    masked = HYPHEN_ID_RE.sub(" ", masked)
    masked = SUB_SUP_NUM_RE.sub(" ", masked)
    masked = masked.replace("---", "   ").replace("--", "  ")
    return masked


def extract_conditions_from_facts(facts_payload):
    """Derive candidate condition/model/dataset identifiers from fact keys."""
    skip_tokens = (
        PROPORTION_KEYS
        | PERCENT_KEYS
        | STAT_SUMMARY_KEYS
        | SPREAD_LEAVES
        | BOUND_LEAVES
        | {
            "eval",
            "csv",
            "optuna",
            "error",
            "dataset",
            "category",
            "summary",
            "best_params",
            "overall",
            "conditions",
            "metrics",
            "metadata",
            "extra",
            "results",
            "timing",
        }
    )
    conds = set()
    for f in facts_payload.get("facts") or []:
        parts = [p for p in str(f.get("key") or "").split(".") if p]
        if len(parts) >= 4 and parts[0] == "csv":
            conds.add(parts[2])
        elif len(parts) >= 4 and parts[0] == "conditions":
            conds.add(parts[1])
        elif len(parts) >= 3 and parts[0] == "eval":
            conds.add(parts[1])
        else:
            for seg in parts[:-1]:
                if seg.lower() not in skip_tokens and not seg.isdigit():
                    conds.add(seg)
    return sorted(conds)


def _extract_table_row_condition(line):
    """If line is a LaTeX or Markdown data row with numeric metric cells, return cleaned row label."""
    cells = None
    if UNESCAPED_AMP_RE.search(line) and (r"\\" in line or UNESCAPED_AMP_RE.search(line.rstrip()[-1:])):
        body = line.split(r"\\", 1)[0]
        cells = [c.strip() for c in UNESCAPED_AMP_RE.split(body)]
    elif line.lstrip().startswith("|") and line.rstrip().endswith("|"):
        inner = [c.strip() for c in line.strip().strip("|").split("|")]
        if inner and not all(re.fullmatch(r"[:\-\s]+", c or "-") for c in inner):
            cells = inner

    if not cells or len(cells) < 2:
        return None

    tail_text = " ".join(cells[1:])
    tail_clean = NON_CLAIM_CMD_RE.sub(" ", tail_text)
    tail_clean = HEADER_CI_RE.sub(" ", tail_clean)
    tail_clean = HYPHEN_ID_RE.sub(" ", tail_clean)
    if not (PCT_RE.search(tail_clean) or SCALAR_TOKEN_RE.search(tail_clean)):
        return None

    first = cells[0].replace(r"\&", "&")
    first = re.sub(r"\\(?:textbf|textit|emph|texttt|mathrm|textsc)\s*\{([^}]*)\}", r"\1", first)
    first = NON_CLAIM_CMD_RE.sub(" ", first)
    first = re.sub(r"\\[a-zA-Z@]+\*?", " ", first)
    first = first.replace("{", "").replace("}", "").replace("$", "")
    first = re.sub(r"\s+", " ", re.sub(r"[*†‡§]+$", "", first)).strip()
    if not first or _try_parse_number(first.replace(",", "")) is not None:
        return None
    return first


def _condition_is_whitelisted(label, allowed_conditions):
    norm_label = re.sub(r"[\s_]+", "-", label.strip().lower())
    for cond in allowed_conditions:
        norm_c = re.sub(r"[\s_]+", "-", cond.strip().lower())
        if not norm_c:
            continue
        if norm_label == norm_c or norm_c in norm_label:
            return True
    return False


def _update_section_context(line, top_section, sub_section):
    sec_m = SECTION_HEADING_RE.search(line)
    if sec_m:
        level, title = sec_m.group(1), sec_m.group(2).strip()
        return (title, "") if level == "section" else (top_section, title)
    md_m = MD_HEADING_RE.match(line)
    if md_m:
        hashes, title = md_m.group(1), md_m.group(2).strip()
        return (title, "") if len(hashes) <= 2 else (top_section, title)
    return top_section, sub_section


def _resolve_pct_roles(line, match, include_bounds):
    prefix_ctx = line[max(0, match.start() - 20) : match.start()]
    right_ctx = line[match.end() : match.end() + 30]
    is_spread_ctx = bool(SPREAD_CTX_RE.search(prefix_ctx))
    left_after_close = prefix_ctx.rsplit("]", 1)[-1]
    right_before_open = right_ctx.split("[", 1)[0]
    is_bound_ctx = ("[" in left_after_close) and ("]" in right_before_open)

    if is_spread_ctx:
        preferred_role = "spread"
        allowed_roles = {"spread"}
    elif is_bound_ctx:
        preferred_role = "bound"
        allowed_roles = {"bound", "primary"}
    else:
        preferred_role = "primary"
        allowed_roles = {"primary"}

    if include_bounds:
        allowed_roles = {"primary", "spread", "bound"}
    return preferred_role, allowed_roles


def check_tex_against_facts(
    tex_text,
    facts_payload,
    tolerance=0.05,
    source_name="draft.tex",
    include_bounds=False,
    check_scalars=False,
    scalar_tolerance=0.02,
    conditions=None,
    strict_sections_only=False,
):
    """Scan .tex/.md text for placeholders, percentages, and optional strict-section scalars/conditions."""
    facts = facts_payload.get("facts") or []
    pct_facts = [f for f in facts if isinstance(f.get("pct"), (int, float))]
    scalar_facts = [
        f
        for f in facts
        if isinstance(f.get("value"), (int, float)) and not isinstance(f.get("value"), bool)
    ]
    allowed_conditions = [c.strip() for c in (conditions or []) if c and c.strip()]

    errors = []
    matched = []
    unmatched = []
    matched_scalars = []
    unmatched_scalars = []
    unknown_conditions = []

    top_section = ""
    sub_section = ""
    table_depth = 0
    math_depth = 0

    for lineno, raw_line in enumerate(tex_text.splitlines(), 1):
        line = COMMENT_RE.sub("", raw_line)

        for tm in TABLE_ENV_RE.finditer(line):
            table_depth += 1 if tm.group(1) == "begin" else -1
            table_depth = max(0, table_depth)

        for dm in DISPLAY_MATH_ENV_RE.finditer(line):
            math_depth += 1 if dm.group(1) == "begin" else -1
            math_depth = max(0, math_depth)

        top_section, sub_section = _update_section_context(line, top_section, sub_section)
        active_section = f"{top_section} / {sub_section}".strip(" /")
        sec_is_strict = _is_strict_section_title(top_section) or _is_strict_section_title(sub_section)
        sec_is_lenient = (not sec_is_strict) and _is_explicitly_lenient_section(top_section)
        in_strict_zone = sec_is_strict or (table_depth > 0 and not sec_is_lenient)

        for pm in PLACEHOLDER_RE.finditer(line):
            errors.append(
                {
                    "file": source_name,
                    "line": lineno,
                    "marker": pm.group(1),
                    "snippet": line.strip()[:160],
                }
            )

        pct_zone = "strict" if in_strict_zone else "lenient"
        if not strict_sections_only or in_strict_zone:
            for m in PCT_RE.finditer(line):
                val_str = m.group(1) if m.group(1) is not None else m.group(2)
                val = float(val_str)
                preferred_role, allowed_roles = _resolve_pct_roles(line, m, include_bounds)

                hits = []
                for f in pct_facts:
                    role = f.get("role") or _fact_role(f.get("key", ""))
                    if role not in allowed_roles:
                        continue
                    diff = abs(val - float(f["pct"]))
                    if diff <= tolerance:
                        hits.append(
                            {
                                "key": f["key"],
                                "role": role,
                                "fact_pct": round(float(f["pct"]), 4),
                                "diff": round(diff, 4),
                                "source": f["source"],
                            }
                        )
                entry = {
                    "file": source_name,
                    "line": lineno,
                    "zone": pct_zone,
                    "section": active_section,
                    "claimed_pct": val,
                    "raw": m.group(0),
                    "snippet": line.strip()[:160],
                }
                if hits:
                    entry["matches"] = sorted(
                        hits,
                        key=lambda x: (0 if x["role"] == preferred_role else 1, x["diff"]),
                    )
                    matched.append(entry)
                else:
                    unmatched.append(entry)

        if check_scalars and in_strict_zone and math_depth == 0:
            masked_line = _mask_non_claim_latex(line)
            for sm in SCALAR_TOKEN_RE.finditer(masked_line):
                raw_num = sm.group(1)
                clean_num = raw_num.replace(",", "")
                val = float(clean_num)
                if _is_allowlisted_scalar(val, clean_num):
                    continue
                s_hits = []
                for f in scalar_facts:
                    fval = float(f["value"])
                    abs_diff = abs(val - fval)
                    max_allowed = max(0.01, scalar_tolerance * abs(fval))
                    if abs_diff <= max_allowed:
                        s_hits.append(
                            {
                                "key": f["key"],
                                "fact_value": fval,
                                "diff": round(abs_diff, 6),
                                "source": f["source"],
                            }
                        )
                s_entry = {
                    "file": source_name,
                    "line": lineno,
                    "kind": "MATCHED_SCALAR" if s_hits else "UNMATCHED_SCALAR",
                    "severity": "info" if s_hits else "error",
                    "section": active_section,
                    "claimed_scalar": val,
                    "raw": raw_num,
                    "snippet": line.strip()[:160],
                }
                if s_hits:
                    s_entry["matches"] = sorted(s_hits, key=lambda x: x["diff"])
                    matched_scalars.append(s_entry)
                else:
                    unmatched_scalars.append(s_entry)

        if allowed_conditions and in_strict_zone:
            row_cond = _extract_table_row_condition(line)
            if row_cond and not _condition_is_whitelisted(row_cond, allowed_conditions):
                unknown_conditions.append(
                    {
                        "file": source_name,
                        "line": lineno,
                        "kind": "UNKNOWN_CONDITION",
                        "severity": "error",
                        "condition": row_cond,
                        "section": active_section,
                        "snippet": line.strip()[:160],
                    }
                )

    report = {
        "file": source_name,
        "tolerance": tolerance,
        "include_bounds": include_bounds,
        "errors": errors,
        "matched": matched,
        "unmatched": unmatched,
    }
    if check_scalars:
        report["scalar_tolerance"] = scalar_tolerance
        report["matched_scalars"] = matched_scalars
        report["unmatched_scalars"] = unmatched_scalars
    if allowed_conditions:
        report["allowed_conditions"] = allowed_conditions
        report["unknown_conditions"] = unknown_conditions
    return report


def verify_edits_in_text(text, absent_patterns=None, present_patterns=None, use_regex=False):
    """Verify absent/present assertions against text, returning structured check results."""
    absent_patterns = absent_patterns or []
    present_patterns = present_patterns or []
    lines = text.splitlines()
    failures = []

    def _find_lines(pattern):
        hits = []
        if use_regex:
            rx = re.compile(pattern)
            for idx, ln in enumerate(lines, 1):
                if rx.search(ln):
                    hits.append(idx)
        else:
            for idx, ln in enumerate(lines, 1):
                if pattern in ln:
                    hits.append(idx)
        return hits

    for pat in absent_patterns:
        hit_lines = _find_lines(pat)
        if hit_lines:
            failures.append(
                {
                    "kind": "absent_found",
                    "pattern": pat,
                    "lines": hit_lines,
                    "message": f"Expected absent pattern found at line(s) {hit_lines}: {pat!r}",
                }
            )

    for pat in present_patterns:
        hit_lines = _find_lines(pat)
        if not hit_lines:
            failures.append(
                {
                    "kind": "present_missing",
                    "pattern": pat,
                    "lines": [],
                    "message": f"Expected present pattern not found: {pat!r}",
                }
            )

    return {"passed": len(failures) == 0, "failures": failures}


def cmd_extract_facts(args):
    try:
        payload = extract_facts_from_files(args.paths)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    if args.json or not args.out:
        print(json.dumps(payload, indent=2))
    else:
        print(
            f"Extracted {len(payload['facts'])} facts from {len(payload['generated_from'])} file(s) -> {args.out}"
        )
    return 0


def cmd_verify_hashes(args):
    facts_path = Path(args.facts_file)
    if not facts_path.is_file():
        print(f"File not found: {facts_path}", file=sys.stderr)
        return 2
    try:
        facts_payload = json.loads(facts_path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        print(f"Invalid JSON in {facts_path}: {exc}", file=sys.stderr)
        return 2

    base_dir = Path(args.base_dir) if args.base_dir else None
    report = verify_fact_hashes(facts_payload, base_dir=base_dir)
    report["facts_file"] = str(facts_path)

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"Hash check {facts_path}: ok={len(report['ok'])}, "
            f"modified={len(report['modified'])}, missing={len(report['missing'])}"
        )
        if report.get("warning"):
            print(f"WARN: {report['warning']}")
        for mod in report["modified"]:
            print(f"MODIFIED: {mod['file']} (expected {mod['expected'][:12]}..., got {mod['actual'][:12]}...)")
        for miss in report["missing"]:
            print(f"MISSING:  {miss}")
    return 0 if report["passed"] else 1


def cmd_check_tex(args):
    tex_path = Path(args.tex_file)
    facts_path = Path(args.facts)
    if not tex_path.is_file() or not facts_path.is_file():
        print("Error: both manuscript file and --facts file must exist.", file=sys.stderr)
        return 2

    tex_text = tex_path.read_text(encoding="utf-8", errors="replace")
    facts_payload = json.loads(facts_path.read_text(encoding="utf-8", errors="replace"))

    cond_list = []
    if args.conditions:
        cond_list.extend(c.strip() for c in args.conditions.split(",") if c.strip())
    if args.conditions_from_facts:
        cond_list.extend(extract_conditions_from_facts(facts_payload))

    report = check_tex_against_facts(
        tex_text,
        facts_payload,
        tolerance=args.tolerance,
        source_name=str(tex_path),
        include_bounds=args.include_bounds,
        check_scalars=args.check_scalars,
        scalar_tolerance=args.scalar_tolerance,
        conditions=cond_list or None,
        strict_sections_only=args.strict_sections_only,
    )

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        extra_msg = ""
        if args.check_scalars:
            extra_msg += f", {len(report.get('unmatched_scalars', []))} unmatched scalar(s)"
        if cond_list:
            extra_msg += f", {len(report.get('unknown_conditions', []))} unknown condition(s)"
        strict_u = sum(1 for u in report["unmatched"] if u.get("zone") == "strict")
        lenient_u = len(report["unmatched"]) - strict_u
        print(
            f"Audit {tex_path}: {len(report['errors'])} placeholder(s), "
            f"{len(report['matched'])} matched % claim(s), "
            f"{len(report['unmatched'])} unmatched % claim(s) ({strict_u} strict, {lenient_u} lenient){extra_msg}"
        )
        for err in report["errors"]:
            print(f"ERROR line {err['line']}: unresolved marker '{err['marker']}' | {err['snippet']}")
        for m in report["matched"]:
            top = m["matches"][0]
            label = "MATCH~" if top["diff"] > 0.01 else "MATCH"
            print(
                f"{label} line {m['line']}: {m['raw']} ~= {top['key']} "
                f"({top['fact_pct']:.2f}%, diff={top['diff']:.2f})"
            )
        for u in report["unmatched"]:
            zone = u.get("zone", "lenient")
            print(
                f"UNMATCHED [{zone}] line {u['line']}: {u['raw']} (verify citation or artifact) | {u['snippet']}"
            )
        for us in report.get("unmatched_scalars") or []:
            print(
                f"UNMATCHED_SCALAR line {us['line']} [{us['section']}]: {us['raw']} | {us['snippet']}"
            )
        for uc in report.get("unknown_conditions") or []:
            print(
                f"UNKNOWN_CONDITION line {uc['line']} [{uc['section']}]: '{uc['condition']}' | {uc['snippet']}"
            )

    has_error = (
        bool(report["errors"])
        or (args.strict and bool(report["unmatched"]))
        or bool(report.get("unmatched_scalars"))
        or bool(report.get("unknown_conditions"))
    )
    return 1 if has_error else 0


def cmd_verify_edits(args):
    target = Path(args.file)
    if not target.is_file():
        print(f"File not found: {target}", file=sys.stderr)
        return 2
    if not args.absent and not args.present:
        print("Error: provide at least one --absent or --present pattern", file=sys.stderr)
        return 2
    text = target.read_text(encoding="utf-8", errors="replace")
    try:
        report = verify_edits_in_text(
            text, absent_patterns=args.absent, present_patterns=args.present, use_regex=args.regex
        )
    except re.error as exc:
        print(f"Invalid regex: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2))
    elif report["passed"]:
        print(f"OK - all assertions passed on {target}")
    else:
        for f in report["failures"]:
            print(f"FAIL: {f['message']}")
    return 0 if report["passed"] else 1


def build_parser():
    ap = argparse.ArgumentParser(description="Audit paper claims against JSON/CSV artifacts.")
    sub = ap.add_subparsers(dest="command", required=True)

    p_ex = sub.add_parser("extract-facts", help="Extract normalized numeric facts and SHA-256 hashes from JSON/CSV files")
    p_ex.add_argument("paths", nargs="+", help="JSON/CSV files or directories")
    p_ex.add_argument("--out", help="Write extracted facts JSON to path")
    p_ex.add_argument("--json", action="store_true")

    p_vh = sub.add_parser("verify-hashes", help="Verify SHA-256 checksums of source artifacts in facts.json")
    p_vh.add_argument("facts_file", help="Path to facts.json produced by extract-facts")
    p_vh.add_argument("--base-dir", help="Optional base directory for resolving relative source paths")
    p_vh.add_argument("--json", action="store_true")

    p_ct = sub.add_parser("check-tex", help="Check .tex/.md percentages, scalars, conditions, and placeholders against facts")
    p_ct.add_argument("tex_file", help="Path to .tex or .md file")
    p_ct.add_argument("--facts", required=True, help="Facts JSON from extract-facts")
    p_ct.add_argument("--tolerance", type=float, default=0.05, help="Allowed percentage-point delta")
    p_ct.add_argument(
        "--include-bounds",
        action="store_true",
        help="Allow standalone percentages to match spread/CI-bound facts",
    )
    p_ct.add_argument(
        "--check-scalars",
        action="store_true",
        help="Opt-in audit of non-percentage scalars in strict sections (Results/Experiments/Ablations) and tables",
    )
    p_ct.add_argument(
        "--scalar-tolerance",
        type=float,
        default=0.02,
        help="Relative tolerance for --check-scalars (default 0.02, minimum absolute 0.01)",
    )
    p_ct.add_argument(
        "--conditions",
        default="",
        help="Comma-separated whitelist of valid table condition/model names in strict sections",
    )
    p_ct.add_argument(
        "--conditions-from-facts",
        action="store_true",
        help="Auto-populate condition whitelist from extracted facts keys",
    )
    p_ct.add_argument(
        "--strict-sections-only",
        action="store_true",
        help="Restrict percentage reconciliation to strict sections (Results/Experiments/Ablations) and strict tables",
    )
    p_ct.add_argument("--strict", action="store_true", help="Exit non-zero if any percentage is unmatched")
    p_ct.add_argument("--json", action="store_true")

    p_ve = sub.add_parser("verify-edits", help="Verify absent/present strings or regexes on disk")
    p_ve.add_argument("file", help="File to verify")
    p_ve.add_argument("--absent", action="append", default=[], help="Pattern that must NOT exist")
    p_ve.add_argument("--present", action="append", default=[], help="Pattern that MUST exist")
    p_ve.add_argument("--regex", action="store_true", help="Treat patterns as regular expressions")
    p_ve.add_argument("--json", action="store_true")
    return ap


def main(argv=None):
    _configure_stdio()
    args = build_parser().parse_args(argv)
    dispatch = {
        "extract-facts": cmd_extract_facts,
        "verify-hashes": cmd_verify_hashes,
        "check-tex": cmd_check_tex,
        "verify-edits": cmd_verify_edits,
    }
    return dispatch[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
