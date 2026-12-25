#!/usr/bin/env python3
"""Statistical intervals and tests for empirical paper results.

Pure Python 3 standard library (Windows, macOS, Linux).
"""
import argparse
import json
import math
import statistics
import sys
from pathlib import Path

Z_TABLE = {
    0.90: 1.6448536269514722,
    0.95: 1.959963984540054,
    0.99: 2.5758293035489004,
}

# Two-sided 95% Student-t critical values (alpha = 0.05) for df = 1..30
T_CRIT_95 = {
    1: 12.706204736432095,
    2: 4.302652729911275,
    3: 3.182446305284263,
    4: 2.7764451051977987,
    5: 2.5705818366147395,
    6: 2.4469118487916806,
    7: 2.3646242510102993,
    8: 2.3060041350333704,
    9: 2.2621571627409915,
    10: 2.2281388519649385,
    11: 2.200985160082949,
    12: 2.1788128296634177,
    13: 2.1603686564610127,
    14: 2.1447866879169273,
    15: 2.131449545559323,
    16: 2.1199052992210112,
    17: 2.1098155778331806,
    18: 2.10092204024096,
    19: 2.093024054408263,
    20: 2.0859634472658364,
    21: 2.079613844727662,
    22: 2.0738730679040147,
    23: 2.0686576104190406,
    24: 2.0638985616280205,
    25: 2.059538552753294,
    26: 2.055529438642871,
    27: 2.0518305164802833,
    28: 2.048407141795244,
    29: 2.045229642132703,
    30: 2.0422724563012373,
}


def _configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def z_for_confidence(confidence):
    """Return two-sided normal critical value z for confidence in (0, 1)."""
    if not (0.0 < confidence < 1.0):
        raise ValueError(f"confidence must be in (0, 1), got {confidence}")
    for key, z_val in Z_TABLE.items():
        if abs(confidence - key) < 1e-12:
            return z_val
    target = (1.0 + confidence) / 2.0
    lo, hi = 0.0, 10.0
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        cdf = 0.5 * (1.0 + math.erf(mid / math.sqrt(2.0)))
        if cdf < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def wilson_interval(k, n, confidence=0.95):
    """Compute Wilson score binomial confidence interval for k successes out of n."""
    if n <= 0:
        raise ValueError(f"n must be > 0, got {n}")
    if k < 0 or k > n:
        raise ValueError(f"k must satisfy 0 <= k <= n, got k={k}, n={n}")
    z = z_for_confidence(confidence)
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half_width = (z / denom) * math.sqrt((p * (1.0 - p) / n) + (z2 / (4.0 * n * n)))
    lower = max(0.0, center - half_width)
    upper = min(1.0, center + half_width)
    return {
        "k": k,
        "n": n,
        "confidence": confidence,
        "proportion": p,
        "lower": lower,
        "upper": upper,
        "pct": p * 100.0,
        "lower_pct": lower * 100.0,
        "upper_pct": upper * 100.0,
    }


def mcnemar_exact(b, c):
    """Compute exact two-sided McNemar test p-value for discordant pairs (b, c)."""
    if b < 0 or c < 0:
        raise ValueError(f"b and c must be >= 0, got b={b}, c={c}")
    n = b + c
    if n == 0:
        return {"b": b, "c": c, "n_discordant": 0, "p_value": 1.0, "method": "exact"}
    if n <= 1000:
        tail = min(b, c)
        numerator = sum(math.comb(n, i) for i in range(tail + 1))
        p_val = min(1.0, (2.0 * numerator) / float(1 << n))
        method = "exact-binomial"
    else:
        chi2 = ((abs(b - c) - 1.0) ** 2) / float(n)
        p_val = math.erfc(math.sqrt(chi2 / 2.0))
        method = "chi2-cc"
    return {
        "b": b,
        "c": c,
        "n_discordant": n,
        "p_value": p_val,
        "method": method,
    }


def multi_seed_stats(values):
    """Compute mean, sample std, median, IQR, SEM, and 95% Student-t CI across seed runs."""
    if len(values) < 2:
        raise ValueError("multi-seed requires at least 2 values")
    n = len(values)
    mean_val = statistics.mean(values)
    std_val = statistics.stdev(values)
    med_val = statistics.median(values)
    q25, _, q75 = statistics.quantiles(values, n=4, method="inclusive")
    sem_val = std_val / math.sqrt(n)
    df = n - 1
    t_crit = T_CRIT_95.get(df, Z_TABLE[0.95])
    margin = t_crit * sem_val
    return {
        "n": n,
        "df": df,
        "mean": mean_val,
        "std": std_val,
        "median": med_val,
        "q25": q25,
        "q75": q75,
        "iqr": q75 - q25,
        "min": min(values),
        "max": max(values),
        "sem": sem_val,
        "t_crit_95": t_crit,
        "ci95_lower": mean_val - margin,
        "ci95_upper": mean_val + margin,
        "ci95_margin": margin,
    }


def holm_bonferroni(p_values, alpha=0.05):
    """Compute step-down Holm-Bonferroni adjusted p-values for a family of tests.

    Accepts a sequence of floats or (label, raw_p) pairs and preserves input order.
    """
    if not p_values:
        raise ValueError("holm-bonferroni requires at least 1 p-value")
    if not (0.0 < alpha < 1.0):
        raise ValueError(f"alpha must be in (0, 1), got {alpha}")
    items = []
    for idx, item in enumerate(p_values):
        if isinstance(item, (tuple, list)):
            if len(item) != 2:
                raise ValueError(f"Expected (label, p_value) pair, got {item!r}")
            label, raw_p = str(item[0]), float(item[1])
        else:
            label, raw_p = f"test_{idx + 1}", float(item)
        if not (0.0 <= raw_p <= 1.0) or math.isnan(raw_p):
            raise ValueError(f"p-value for '{label}' must be in [0, 1], got {raw_p}")
        items.append((label, raw_p))

    m = len(items)
    ordered = sorted(enumerate(items), key=lambda x: (x[1][1], x[0]))
    running_max = 0.0
    results = [None] * m
    for rank_idx, (orig_idx, (label, raw_p)) in enumerate(ordered):
        mult = m - rank_idx
        running_max = max(running_max, min(1.0, raw_p * mult))
        results[orig_idx] = {
            "label": label,
            "raw_p": raw_p,
            "rank": rank_idx + 1,
            "multiplier": mult,
            "m": m,
            "p_holm": running_max,
            "alpha": alpha,
            "reject": running_max < alpha,
        }
    return results


def parse_eval_json(data, source_name="", confidence=0.95):
    """Extract confusion matrix metrics and Wilson CIs from an evaluation JSON dict."""
    meta = data.get("metadata") or {}
    overall = data.get("overall") or {}
    cm = overall.get("confusion_matrix")
    if not isinstance(cm, list) or len(cm) != 2 or len(cm[0]) != 2 or len(cm[1]) != 2:
        raise ValueError(f"{source_name}: missing 2x2 overall.confusion_matrix")
    tn, fp = int(cm[0][0]), int(cm[0][1])
    fn, tp = int(cm[1][0]), int(cm[1][1])
    total = tn + fp + fn + tp
    if total <= 0:
        raise ValueError(f"{source_name}: confusion matrix sums to 0")

    dataset = meta.get("selected_dataset") or Path(source_name).stem or "Unknown"
    acc_ci = wilson_interval(tp + tn, total, confidence=confidence)
    prec_denom = tp + fp
    rec_denom = tp + fn
    prec_ci = wilson_interval(tp, prec_denom, confidence=confidence) if prec_denom > 0 else None
    rec_ci = wilson_interval(tp, rec_denom, confidence=confidence) if rec_denom > 0 else None
    f1 = (2.0 * tp) / float(2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else 0.0

    warnings = []
    reported_acc = overall.get("accuracy")
    if isinstance(reported_acc, (int, float)) and abs(reported_acc - acc_ci["proportion"]) > 1e-6:
        warnings.append(
            f"Reported accuracy {reported_acc:.6f} differs from matrix {(tp + tn)/total:.6f}"
        )

    return {
        "dataset": str(dataset),
        "source": str(source_name),
        "n": total,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "tp": tp,
        "accuracy": acc_ci,
        "precision": prec_ci,
        "recall": rec_ci,
        "f1": f1,
        "f1_pct": f1 * 100.0,
        "warnings": warnings,
    }


def format_eval_latex_rows(rows):
    """Format parsed eval rows into IEEE/booktabs LaTeX rows."""
    out = []
    for r in rows:
        acc = r["accuracy"]
        prec = r["precision"]
        rec = r["recall"]
        acc_str = f"{acc['pct']:.2f} [{acc['lower_pct']:.2f}, {acc['upper_pct']:.2f}]"
        prec_str = (
            f"{prec['pct']:.2f} [{prec['lower_pct']:.2f}, {prec['upper_pct']:.2f}]"
            if prec
            else "--"
        )
        rec_str = (
            f"{rec['pct']:.2f} [{rec['lower_pct']:.2f}, {rec['upper_pct']:.2f}]"
            if rec
            else "--"
        )
        out.append(
            f"{r['dataset']} & {r['n']} & {acc_str} & {prec_str} & {rec_str} & {r['f1_pct']:.2f} \\\\"
        )
    return out


def cmd_wilson(args):
    res = wilson_interval(args.k, args.n, confidence=args.confidence)
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    pct_label = int(round(res["confidence"] * 100))
    print(
        f"{res['k']}/{res['n']} = {res['pct']:.2f}% "
        f"({pct_label}% Wilson CI: [{res['lower_pct']:.2f}%, {res['upper_pct']:.2f}%])"
    )
    return 0


def cmd_from_eval(args):
    rows = []
    for path_str in args.files:
        p = Path(path_str)
        if not p.is_file():
            print(f"File not found: {p}", file=sys.stderr)
            return 2
        data = json.loads(p.read_text(encoding="utf-8"))
        rows.append(parse_eval_json(data, source_name=str(p), confidence=args.confidence))

    if args.json:
        print(json.dumps(rows, indent=2))
        return 0

    for w_row in rows:
        for msg in w_row["warnings"]:
            print(f"WARN ({w_row['source']}): {msg}", file=sys.stderr)

    if args.latex:
        print("% Columns: Dataset & N & Acc [95% CI] & Prec [95% CI] & Rec [95% CI] & F1")
        for line in format_eval_latex_rows(rows):
            print(line)
        return 0

    for r in rows:
        acc = r["accuracy"]
        prec = r["precision"]
        rec = r["recall"]
        print(f"=== {r['dataset']} (N={r['n']}, TN={r['tn']} FP={r['fp']} FN={r['fn']} TP={r['tp']}) ===")
        print(f"  Accuracy : {acc['pct']:.2f}% [{acc['lower_pct']:.2f}%, {acc['upper_pct']:.2f}%]")
        if prec:
            print(f"  Precision: {prec['pct']:.2f}% [{prec['lower_pct']:.2f}%, {prec['upper_pct']:.2f}%]")
        if rec:
            print(f"  Recall   : {rec['pct']:.2f}% [{rec['lower_pct']:.2f}%, {rec['upper_pct']:.2f}%]")
        print(f"  F1 Score : {r['f1_pct']:.2f}%")
    return 0


def cmd_mcnemar(args):
    res = mcnemar_exact(args.b, args.c)
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    print(
        f"McNemar ({res['method']}): b={res['b']}, c={res['c']}, "
        f"discordant={res['n_discordant']}, p={res['p_value']:.6g}"
    )
    return 0


def cmd_multi_seed(args):
    res = multi_seed_stats(args.values)
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    print(
        f"n={res['n']}: mean={res['mean']:.4f} +/- std={res['std']:.4f} "
        f"(median={res['median']:.4f}, IQR={res['iqr']:.4f}, "
        f"SEM={res['sem']:.4f}, 95% t-CI: [{res['ci95_lower']:.4f}, {res['ci95_upper']:.4f}])"
    )
    return 0


def _parse_holm_tokens(tokens):
    parsed = []
    for idx, tok in enumerate(tokens, 1):
        if "=" in tok:
            label, val_str = tok.split("=", 1)
            label = label.strip() or f"test_{idx}"
            parsed.append((label, float(val_str)))
        else:
            parsed.append((f"test_{idx}", float(tok)))
    return parsed


def cmd_holm(args):
    pairs = _parse_holm_tokens(args.pvalues)
    res = holm_bonferroni(pairs, alpha=args.alpha)
    if args.json:
        print(json.dumps(res, indent=2))
        return 0
    print(f"Holm-Bonferroni step-down (m={len(res)}, alpha={args.alpha:g}):")
    for item in sorted(res, key=lambda x: x["rank"]):
        verdict = "REJECT H0" if item["reject"] else "retain H0"
        print(
            f"  [r={item['rank']}/{item['m']}, x{item['multiplier']}] {item['label']}: "
            f"raw_p={item['raw_p']:.6g} -> p_Holm={item['p_holm']:.6g} ({verdict})"
        )
    return 0


def build_parser():
    ap = argparse.ArgumentParser(description="Compute statistical CIs and tests from results.")
    sub = ap.add_subparsers(dest="command", required=True)

    p_w = sub.add_parser("wilson", help="Wilson score confidence interval for k/n")
    p_w.add_argument("k", type=int, help="Success count")
    p_w.add_argument("n", type=int, help="Total trials")
    p_w.add_argument("--confidence", type=float, default=0.95)
    p_w.add_argument("--json", action="store_true")

    p_e = sub.add_parser("from-eval", help="Compute metrics + Wilson CIs from evaluation JSONs")
    p_e.add_argument("files", nargs="+", help="Evaluation JSON path(s)")
    p_e.add_argument("--confidence", type=float, default=0.95)
    p_e.add_argument("--latex", action="store_true", help="Print booktabs LaTeX rows")
    p_e.add_argument("--json", action="store_true")

    p_m = sub.add_parser("mcnemar", help="Exact two-sided McNemar test on discordant counts")
    p_m.add_argument("b", type=int, help="Model A right, Model B wrong")
    p_m.add_argument("c", type=int, help="Model A wrong, Model B right")
    p_m.add_argument("--json", action="store_true")

    p_s = sub.add_parser("multi-seed", help="Mean, SD, median, IQR, SEM, and 95% Student-t CI across seeds")
    p_s.add_argument("values", nargs="+", type=float, help="Numeric metric values")
    p_s.add_argument("--json", action="store_true")

    p_h = sub.add_parser("holm", help="Step-down Holm-Bonferroni adjustment for multiple p-values")
    p_h.add_argument("pvalues", nargs="+", help="Raw p-values as floats or label=float tokens")
    p_h.add_argument("--alpha", type=float, default=0.05, help="Family-wise significance threshold")
    p_h.add_argument("--json", action="store_true")
    return ap


def main(argv=None):
    _configure_stdio()
    args = build_parser().parse_args(argv)
    dispatch = {
        "wilson": cmd_wilson,
        "from-eval": cmd_from_eval,
        "mcnemar": cmd_mcnemar,
        "multi-seed": cmd_multi_seed,
        "holm": cmd_holm,
    }
    try:
        return dispatch[args.command](args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
