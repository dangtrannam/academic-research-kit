#!/usr/bin/env python3
"""Deterministic claim-to-artifact extraction, TeX reconciliation, and edit checks.

Pure Python 3 standard library (Windows, macOS, Linux).
"""
import argparse
import json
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
            pct = None
            if leaf_lower in PERCENT_KEYS or leaf_lower.endswith("_pct"):
                pct = fv
            elif leaf_lower in PROPORTION_KEYS and 0.0 <= fv <= 1.0:
                pct = fv * 100.0
            elif leaf_lower in STAT_SUMMARY_KEYS and parent_has_proportion:
                if parent_is_unit_stat:
                    pct = fv * 100.0
                elif 0.0 <= fv <= 115.0:
                    pct = fv
            _add_fact(facts, source, "generic", key_path, v, pct=pct)
        elif isinstance(v, dict) and depth < max_depth:
            _walk_generic(v, source, facts, prefix=key_path, depth=depth + 1, max_depth=max_depth)


def _extract_generic_facts(data, source, facts):
    _walk_generic(data, source, facts, prefix="", depth=0, max_depth=8)


def extract_facts_from_files(paths):
    """Collect JSON files (recursively for directories) and extract normalized facts."""
    json_files = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            json_files.extend(sorted(p.rglob("*.json")))
        elif p.is_file():
            json_files.append(p)
        else:
            raise FileNotFoundError(f"Path not found: {p}")

    seen = set()
    unique_files = []
    for f in json_files:
        norm = str(f.resolve())
        if norm not in seen:
            seen.add(norm)
            unique_files.append(f)

    facts = []
    for jf in unique_files:
        data = json.loads(jf.read_text(encoding="utf-8", errors="replace"))
        if isinstance(data, dict) and isinstance(data.get("overall"), dict) and (
            "accuracy" in data["overall"] or "confusion_matrix" in data["overall"]
        ):
            _extract_evaluation_facts(data, jf, facts)
        elif isinstance(data, dict) and "best_value" in data and "total_trials" in data:
            _extract_optuna_facts(data, jf, facts)
        elif isinstance(data, dict) and ("detailed_results" in data or "category_breakdown" in data):
            _extract_error_analysis_facts(data, jf, facts)
        else:
            _extract_generic_facts(data, jf, facts)

    return {"generated_from": [str(f) for f in unique_files], "facts": facts}


def check_tex_against_facts(
    tex_text, facts_payload, tolerance=0.05, source_name="draft.tex", include_bounds=False
):
    """Scan .tex/.md text for placeholders and match percentage claims against facts."""
    facts = facts_payload.get("facts") or []
    pct_facts = [f for f in facts if isinstance(f.get("pct"), (int, float))]

    errors = []
    matched = []
    unmatched = []

    for lineno, raw_line in enumerate(tex_text.splitlines(), 1):
        line = COMMENT_RE.sub("", raw_line)
        for pm in PLACEHOLDER_RE.finditer(line):
            errors.append(
                {
                    "file": source_name,
                    "line": lineno,
                    "marker": pm.group(1),
                    "snippet": line.strip()[:160],
                }
            )

        for m in PCT_RE.finditer(line):
            val_str = m.group(1) if m.group(1) is not None else m.group(2)
            val = float(val_str)
            prefix_ctx = line[max(0, m.start() - 20) : m.start()]
            right_ctx = line[m.end() : m.end() + 30]
            is_spread_ctx = bool(SPREAD_CTX_RE.search(prefix_ctx))
            left_after_close = prefix_ctx.rsplit("]", 1)[-1]
            right_before_open = right_ctx.split("[", 1)[0]
            is_bound_ctx = ("[" in left_after_close) and ("]" in right_before_open)

            if is_spread_ctx:
                preferred_role = "spread"
                allowed_roles = {"primary", "spread", "bound"} if include_bounds else {"spread"}
            elif is_bound_ctx:
                preferred_role = "bound"
                allowed_roles = {"primary", "spread", "bound"} if include_bounds else {"bound", "primary"}
            else:
                preferred_role = "primary"
                allowed_roles = {"primary", "spread", "bound"} if include_bounds else {"primary"}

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

    return {
        "file": source_name,
        "tolerance": tolerance,
        "include_bounds": include_bounds,
        "errors": errors,
        "matched": matched,
        "unmatched": unmatched,
    }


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


def cmd_check_tex(args):
    tex_path = Path(args.tex_file)
    facts_path = Path(args.facts)
    if not tex_path.is_file() or not facts_path.is_file():
        print("Error: both manuscript file and --facts file must exist.", file=sys.stderr)
        return 2

    tex_text = tex_path.read_text(encoding="utf-8", errors="replace")
    facts_payload = json.loads(facts_path.read_text(encoding="utf-8", errors="replace"))
    report = check_tex_against_facts(
        tex_text,
        facts_payload,
        tolerance=args.tolerance,
        source_name=str(tex_path),
        include_bounds=args.include_bounds,
    )

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(
            f"Audit {tex_path}: {len(report['errors'])} placeholder(s), "
            f"{len(report['matched'])} matched % claim(s), "
            f"{len(report['unmatched'])} unmatched % claim(s)"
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
            print(
                f"UNMATCHED line {u['line']}: {u['raw']} (verify citation or artifact) | {u['snippet']}"
            )

    has_error = bool(report["errors"]) or (args.strict and bool(report["unmatched"]))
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
    ap = argparse.ArgumentParser(description="Audit paper claims against JSON artifacts.")
    sub = ap.add_subparsers(dest="command", required=True)

    p_ex = sub.add_parser("extract-facts", help="Extract normalized numeric facts from JSONs")
    p_ex.add_argument("paths", nargs="+", help="JSON files or directories")
    p_ex.add_argument("--out", help="Write extracted facts JSON to path")
    p_ex.add_argument("--json", action="store_true")

    p_ct = sub.add_parser("check-tex", help="Check .tex/.md percentages and placeholders against facts")
    p_ct.add_argument("tex_file", help="Path to .tex or .md file")
    p_ct.add_argument("--facts", required=True, help="Facts JSON from extract-facts")
    p_ct.add_argument("--tolerance", type=float, default=0.05, help="Allowed percentage-point delta")
    p_ct.add_argument(
        "--include-bounds",
        action="store_true",
        help="Allow standalone percentages to match spread/CI-bound facts",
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
        "check-tex": cmd_check_tex,
        "verify-edits": cmd_verify_edits,
    }
    return dispatch[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
