#!/usr/bin/env python3
"""Programmatic paper search, BibTeX retrieval, and offline .bib validation.

Pure Python 3 standard library (Windows, macOS, Linux).
"""
import argparse
import json
import re
import shlex
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ATOM_NS = {
    "a": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
}
USER_AGENT = "AcademicResearchKit/1.2 (https://github.com/dangtrannam/academic-research-kit)"
PLACEHOLDER_KEY_RE = re.compile(r"(?:PLACEHOLDER|TODO|TBD|VERIFY)", re.IGNORECASE)
WITHDRAWN_SUMMARY_RE = re.compile(r"\b(?:withdrawn|retracted)\b", re.IGNORECASE)
WITHDRAWN_COMMENT_RE = re.compile(r"\b(?:withdrawn|retracted|misleading\s+results?)\b", re.IGNORECASE)
SKIP_ENTRY_TYPES = {"comment", "string", "preamble"}
REQUIRED_FIELDS = ("title", "year")


def _configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass


def _http_get(url, headers=None, timeout=20):
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def parse_arxiv_atom(xml_bytes):
    """Parse arXiv Atom XML payload into normalized entry dicts."""
    root = ET.fromstring(xml_bytes)
    total_el = root.find("opensearch:totalResults", ATOM_NS)
    total_results = int(total_el.text.strip()) if total_el is not None and total_el.text else None
    entries = []
    for entry in root.findall("a:entry", ATOM_NS):
        title_el = entry.find("a:title", ATOM_NS)
        id_el = entry.find("a:id", ATOM_NS)
        summary_el = entry.find("a:summary", ATOM_NS)
        pub_el = entry.find("a:published", ATOM_NS)
        upd_el = entry.find("a:updated", ATOM_NS)
        if id_el is None or not id_el.text:
            continue
        raw_id_url = id_el.text.strip()
        versioned_id = raw_id_url.split("/abs/")[-1] if "/abs/" in raw_id_url else raw_id_url
        base_id = re.sub(r"v\d+$", "", versioned_id)
        title = re.sub(r"\s+", " ", (title_el.text or "").strip()) if title_el is not None else ""
        summary = re.sub(r"\s+", " ", (summary_el.text or "").strip()) if summary_el is not None else ""
        authors = [
            a.find("a:name", ATOM_NS).text.strip()
            for a in entry.findall("a:author", ATOM_NS)
            if a.find("a:name", ATOM_NS) is not None and a.find("a:name", ATOM_NS).text
        ]
        cats = [c.get("term") for c in entry.findall("a:category", ATOM_NS) if c.get("term")]
        primary_el = entry.find("arxiv:primary_category", ATOM_NS)
        primary_cat = primary_el.get("term") if primary_el is not None else (cats[0] if cats else "cs.CV")
        comment_el = entry.find("arxiv:comment", ATOM_NS)
        journal_el = entry.find("arxiv:journal_ref", ATOM_NS)
        comment = re.sub(r"\s+", " ", (comment_el.text or "").strip()) if comment_el is not None else ""
        journal_ref = re.sub(r"\s+", " ", (journal_el.text or "").strip()) if journal_el is not None else ""
        published = pub_el.text.strip()[:10] if pub_el is not None and pub_el.text else ""
        updated = upd_el.text.strip()[:10] if upd_el is not None and upd_el.text else ""
        withdrawn = bool(WITHDRAWN_SUMMARY_RE.search(summary) or WITHDRAWN_COMMENT_RE.search(comment))
        entries.append(
            {
                "id": base_id,
                "versioned_id": versioned_id,
                "title": title,
                "authors": authors,
                "published": published,
                "updated": updated,
                "year": published[:4] if len(published) >= 4 else "",
                "primary_category": primary_cat,
                "categories": cats,
                "comment": comment,
                "journal_ref": journal_ref,
                "summary": summary,
                "withdrawn": withdrawn,
                "abs_url": f"https://arxiv.org/abs/{versioned_id}",
                "pdf_url": f"https://arxiv.org/pdf/{versioned_id}",
            }
        )
    return {"total_results": total_results, "entries": entries}


def _clean_cite_token(text):
    return re.sub(r"[^a-zA-Z0-9]+", "", text)


def entry_to_bibtex(entry):
    """Format a parsed arXiv entry dict into a version-pinned BibTeX @article."""
    authors = entry.get("authors") or ["Unknown"]
    first_surname = _clean_cite_token(authors[0].split()[-1]) or "Unknown"
    year = entry.get("year") or "0000"
    ver_id = entry.get("versioned_id") or entry.get("id") or "unknown"
    key_suffix = _clean_cite_token(ver_id)
    key = f"{first_surname}{year}_{key_suffix}"
    author_field = " and ".join(authors)
    journal_field = entry.get("journal_ref") or f"arXiv preprint arXiv:{ver_id}"
    lines = [
        f"@article{{{key},",
        f"  title         = {{{{{entry.get('title', '')}}}}},",
        f"  author        = {{{author_field}}},",
        f"  year          = {{{year}}},",
        f"  journal       = {{{journal_field}}},",
        f"  eprint        = {{{ver_id}}},",
        "  archivePrefix = {arXiv},",
        f"  primaryClass  = {{{entry.get('primary_category', 'cs.CV')}}},",
        f"  url           = {{{entry.get('abs_url', '')}}},",
        "}",
    ]
    return "\n".join(lines)


def crossref_to_bibtex(message):
    """Convert a CrossRef /works/<doi> JSON 'message' dict into BibTeX."""
    doi = message.get("DOI", "")
    title_list = message.get("title") or [""]
    title = re.sub(r"\s+", " ", str(title_list[0]).strip())
    authors_raw = message.get("author") or []
    author_names = []
    for a in authors_raw:
        family = (a.get("family") or "").strip()
        given = (a.get("given") or "").strip()
        if family and given:
            author_names.append(f"{given} {family}")
        elif family or given:
            author_names.append(family or given)
    if not author_names:
        author_names = ["Unknown"]

    year = ""
    for date_key in ("published-print", "published-online", "issued", "created"):
        parts = (message.get(date_key) or {}).get("date-parts") or []
        if parts and parts[0]:
            year = str(parts[0][0])
            break

    first_surname = _clean_cite_token(author_names[0].split()[-1]) or "Unknown"
    doi_token = _clean_cite_token(doi.split("/")[-1])[:16] or "doi"
    key = f"{first_surname}{year or '0000'}_{doi_token}"

    container = (message.get("container-title") or [""])[0]
    cr_type = message.get("type", "")
    entry_type = "inproceedings" if "proceedings" in cr_type else "article"
    venue_field = "booktitle" if entry_type == "inproceedings" else "journal"

    lines = [
        f"@{entry_type}{{{key},",
        f"  title     = {{{{{title}}}}},",
        f"  author    = {{{' and '.join(author_names)}}},",
        f"  year      = {{{year}}},",
    ]
    if container:
        lines.append(f"  {venue_field:<9} = {{{container}}},")
    if message.get("volume"):
        lines.append(f"  volume    = {{{message['volume']}}},")
    if message.get("issue"):
        lines.append(f"  number    = {{{message['issue']}}},")
    if message.get("page"):
        lines.append(f"  pages     = {{{message['page']}}},")
    if doi:
        lines.append(f"  doi       = {{{doi}}},")
        lines.append(f"  url       = {{https://doi.org/{doi}}},")
    lines.append("}")
    return "\n".join(lines)


def _split_bib_entries(text):
    """Yield (start_line, entry_type, key, body_text, balanced_ok) for @entries."""
    i, n = 0, len(text)
    entries = []
    while i < n:
        at_pos = text.find("@", i)
        if at_pos == -1:
            break
        line_no = text.count("\n", 0, at_pos) + 1
        m = re.match(r"@([A-Za-z][A-Za-z0-9_-]*)\s*([{(])", text[at_pos:])
        if not m:
            i = at_pos + 1
            continue
        entry_type = m.group(1).lower()
        open_ch = m.group(2)
        close_ch = "}" if open_ch == "{" else ")"
        pos = at_pos + m.end()
        depth = 1
        in_quote = False
        escaped = False
        while pos < n and depth > 0:
            ch = text[pos]
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"' and depth == 1:
                in_quote = not in_quote
            elif not in_quote:
                if ch == open_ch:
                    depth += 1
                elif ch == close_ch:
                    depth -= 1
            pos += 1
        balanced_ok = depth == 0
        inner = text[at_pos + m.end() : pos - (1 if balanced_ok else 0)]
        key = ""
        if entry_type not in SKIP_ENTRY_TYPES:
            comma_idx = inner.find(",")
            if comma_idx != -1:
                key = inner[:comma_idx].strip()
                body = inner[comma_idx + 1 :]
            else:
                body = inner
        else:
            body = inner
        entries.append((line_no, entry_type, key, body, balanced_ok))
        i = pos
    return entries


def _extract_bib_fields(body):
    """Extract lowercase field names defined in an entry body."""
    fields = set()
    i, n = 0, len(body)
    depth = 0
    in_quote = False
    escaped = False
    while i < n:
        ch = body[i]
        if escaped:
            escaped = False
            i += 1
            continue
        if ch == "\\":
            escaped = True
            i += 1
            continue
        if ch == '"' and depth == 0:
            in_quote = not in_quote
            i += 1
            continue
        if not in_quote:
            if ch == "{":
                depth += 1
                i += 1
                continue
            if ch == "}" and depth > 0:
                depth -= 1
                i += 1
                continue
        if depth == 0 and not in_quote:
            m = re.match(r"\s*([A-Za-z][A-Za-z0-9_-]*)\s*=", body[i:])
            if m:
                fields.add(m.group(1).lower())
                i += m.end()
                continue
        i += 1
    return fields


def validate_bib_text(text):
    """Validate .bib syntax, duplicate/placeholder keys, and core fields."""
    errors = []
    warnings = []
    seen_keys = {}
    entries = _split_bib_entries(text)
    if not entries and text.strip():
        errors.append({"line": 1, "key": "", "message": "No BibTeX entries parsed"})
        return {"errors": errors, "warnings": warnings, "entry_count": 0}

    checked_count = 0
    for line_no, entry_type, key, body, balanced_ok in entries:
        if not balanced_ok:
            errors.append(
                {
                    "line": line_no,
                    "key": key or entry_type,
                    "message": f"Unbalanced delimiter in @{entry_type} entry",
                }
            )
            continue
        if entry_type in SKIP_ENTRY_TYPES:
            continue
        checked_count += 1
        if not key:
            errors.append(
                {
                    "line": line_no,
                    "key": "",
                    "message": f"Missing citation key in @{entry_type} entry",
                }
            )
            continue
        if key in seen_keys:
            errors.append(
                {
                    "line": line_no,
                    "key": key,
                    "message": f"Duplicate citation key '{key}' (first defined at line {seen_keys[key]})",
                }
            )
        else:
            seen_keys[key] = line_no
        if PLACEHOLDER_KEY_RE.search(key):
            errors.append(
                {
                    "line": line_no,
                    "key": key,
                    "message": f"Unresolved placeholder citation key '{key}'",
                }
            )
        fields = _extract_bib_fields(body)
        if "author" not in fields and "editor" not in fields:
            warnings.append(
                {
                    "line": line_no,
                    "key": key,
                    "message": f"Entry '{key}' missing 'author' or 'editor' field",
                }
            )
        for req in REQUIRED_FIELDS:
            if req not in fields:
                warnings.append(
                    {
                        "line": line_no,
                        "key": key,
                        "message": f"Entry '{key}' missing '{req}' field",
                    }
                )
        if entry_type == "article" and "journal" not in fields:
            warnings.append(
                {
                    "line": line_no,
                    "key": key,
                    "message": f"Entry '{key}' (@article) missing 'journal' field (required by IEEEtran.bst)",
                }
            )
        elif entry_type in ("inproceedings", "conference") and "booktitle" not in fields:
            warnings.append(
                {
                    "line": line_no,
                    "key": key,
                    "message": f"Entry '{key}' (@{entry_type}) missing 'booktitle' field",
                }
            )
    return {"errors": errors, "warnings": warnings, "entry_count": checked_count}


def build_arxiv_search_query(query="", author="", category="", raw_query=""):
    """Build an arXiv Atom API search_query string."""
    query = (query or "").strip()
    author = (author or "").strip()
    category = (category or "").strip()
    raw_query = (raw_query or "").strip()
    if query and raw_query:
        raise ValueError("Use either positional query or --raw-query, not both.")
    parts = []
    if raw_query:
        if author or category:
            parts.append(f"({raw_query})")
        else:
            parts.append(raw_query)
    elif query:
        try:
            tokens = shlex.split(query)
        except ValueError:
            tokens = query.split()
        for tok in tokens:
            tok = tok.strip()
            if not tok:
                continue
            if " " in tok:
                parts.append(f'all:"{tok}"')
            else:
                parts.append(f"all:{tok}")
    if author:
        parts.append(f'au:"{author}"' if " " in author else f"au:{author}")
    if category:
        parts.append(f"cat:{category}")
    if not parts:
        raise ValueError("Provide a query, --raw-query, --author, or --category.")
    return " AND ".join(parts)


def extract_crossref_alerts(message):
    """Return concise warning strings for CrossRef update-to notices or retracted titles."""
    alerts = []
    for item in message.get("update-to") or []:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("type") or item.get("label") or "update").strip()
        upd_doi = str(item.get("DOI") or "").strip()
        if upd_doi:
            alerts.append(f"update-to ({kind}: {upd_doi})")
        else:
            alerts.append(f"update-to ({kind})")
    title_list = message.get("title") or []
    title = re.sub(r"\s+", " ", str(title_list[0]).strip()) if title_list else ""
    if re.match(r"^(?:retracted|withdrawn)\b", title, re.IGNORECASE):
        alerts.append("title indicates retraction/withdrawal")
    return alerts


def cmd_arxiv(args):
    try:
        search_query = build_arxiv_search_query(
            query=args.query,
            author=args.author,
            category=args.category,
            raw_query=args.raw_query,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    sort_map = {"relevance": "relevance", "date": "submittedDate", "updated": "lastUpdatedDate"}
    params = {
        "search_query": search_query,
        "max_results": str(args.max),
        "sortBy": sort_map[args.sort],
        "sortOrder": "descending",
    }
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params)
    if args.delay > 0:
        time.sleep(args.delay)
    try:
        data = _http_get(url)
    except urllib.error.HTTPError as exc:
        print(f"arXiv HTTP error {exc.code}: {exc.reason}", file=sys.stderr)
        return 1
    except urllib.error.URLError as exc:
        print(f"arXiv network error: {exc.reason}", file=sys.stderr)
        return 1

    parsed = parse_arxiv_atom(data)
    if args.json:
        print(json.dumps(parsed, indent=2))
        return 0

    print(f"Found {parsed['total_results']} results (showing {len(parsed['entries'])})\n")
    for idx, item in enumerate(parsed["entries"], 1):
        flag = " [WITHDRAWN]" if item["withdrawn"] else ""
        print(f"{idx}. [{item['versioned_id']}]{flag} {item['title']}")
        print(f"   Authors: {', '.join(item['authors'])}")
        print(f"   Published: {item['published']} | Category: {item['primary_category']}")
        if item.get("comment"):
            print(f"   Comment: {item['comment']}")
        if item.get("journal_ref"):
            print(f"   Journal-Ref: {item['journal_ref']}")
        print(f"   URL: {item['abs_url']}")
        print(f"   Abstract: {item['summary'][:260]}{'...' if len(item['summary']) > 260 else ''}\n")
    return 0


def cmd_arxiv_bib(args):
    id_list = ",".join(i.strip() for i in args.ids if i.strip())
    url = f"https://export.arxiv.org/api/query?id_list={urllib.parse.quote(id_list)}"
    if args.delay > 0:
        time.sleep(args.delay)
    try:
        data = _http_get(url)
    except (urllib.error.HTTPError, urllib.error.URLError) as exc:
        print(f"arXiv fetch failed: {exc}", file=sys.stderr)
        return 1
    parsed = parse_arxiv_atom(data)
    if not parsed["entries"]:
        print("No arXiv entries returned.", file=sys.stderr)
        return 1
    blocks = []
    for entry in parsed["entries"]:
        if entry["withdrawn"]:
            print(f"% WARNING: {entry['versioned_id']} appears withdrawn", file=sys.stderr)
        if entry.get("journal_ref"):
            print(
                f"% NOTE: {entry['versioned_id']} has journal_ref: {entry['journal_ref']}",
                file=sys.stderr,
            )
        if entry.get("comment"):
            print(
                f"% NOTE: {entry['versioned_id']} comment: {entry['comment']}",
                file=sys.stderr,
            )
        blocks.append(entry_to_bibtex(entry))
    print("\n\n".join(blocks))
    return 0


def _lookup_single_doi(doi):
    cr_url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='/')}"
    cr_err = None
    try:
        raw = _http_get(cr_url)
        payload = json.loads(raw.decode("utf-8"))
        message = payload["message"]
        title_list = message.get("title") or [""]
        title = re.sub(r"\s+", " ", str(title_list[0]).strip())
        year = ""
        for date_key in ("published-print", "published-online", "issued", "created"):
            parts = (message.get(date_key) or {}).get("date-parts") or []
            if parts and parts[0]:
                year = str(parts[0][0])
                break
        return {
            "doi": doi,
            "ok": True,
            "source": "crossref",
            "title": title,
            "year": year,
            "alerts": extract_crossref_alerts(message),
            "bibtex": crossref_to_bibtex(message),
        }
    except (urllib.error.HTTPError, urllib.error.URLError, KeyError, json.JSONDecodeError) as exc:
        cr_err = exc

    doi_url = f"https://doi.org/{urllib.parse.quote(doi, safe='/')}"
    try:
        raw = _http_get(doi_url, headers={"Accept": "application/x-bibtex"})
        text = raw.decode("utf-8", errors="replace").strip()
        if text.startswith("@"):
            return {
                "doi": doi,
                "ok": True,
                "source": "doi-negotiation",
                "title": "",
                "year": "",
                "alerts": [],
                "bibtex": text,
            }
        raise ValueError("DOI response was not BibTeX")
    except (urllib.error.HTTPError, urllib.error.URLError, ValueError) as exc:
        return {
            "doi": doi,
            "ok": False,
            "source": "",
            "title": "",
            "year": "",
            "alerts": [],
            "bibtex": "",
            "error": f"CrossRef={cr_err}; content-negotiation={exc}",
        }


def cmd_doi(args):
    dois = [d.strip() for d in args.dois if d.strip()]
    if not dois:
        print("Error: provide at least one DOI.", file=sys.stderr)
        return 2
    results = []
    blocks = []
    failed = False
    for idx, doi in enumerate(dois):
        if idx > 0 and args.delay > 0:
            time.sleep(args.delay)
        rec = _lookup_single_doi(doi)
        results.append(rec)
        if rec["ok"]:
            for alert in rec["alerts"]:
                print(f"% WARNING: DOI {doi} {alert}", file=sys.stderr)
            blocks.append(rec["bibtex"])
        else:
            failed = True
            print(f"DOI lookup failed for '{doi}': {rec['error']}", file=sys.stderr)
    if args.json:
        print(json.dumps(results, indent=2))
    elif blocks:
        print("\n\n".join(blocks))
    return 1 if failed else 0


def cmd_check_bib(args):
    bib_path = Path(args.bib_file)
    if not bib_path.is_file():
        print(f"File not found: {bib_path}", file=sys.stderr)
        return 2
    text = bib_path.read_text(encoding="utf-8", errors="replace")
    report = validate_bib_text(text)
    report["file"] = str(bib_path)
    if args.json:
        print(json.dumps(report, indent=2))
        return 1 if report["errors"] else 0

    print(f"Checked {report['entry_count']} entries in {bib_path}")
    for err in report["errors"]:
        print(f"ERROR line {err['line']}: {err['message']}")
    for warn in report["warnings"]:
        print(f"WARN  line {warn['line']}: {warn['message']}")
    if not report["errors"] and not report["warnings"]:
        print("OK - no BibTeX errors or missing-field warnings.")
    return 1 if report["errors"] else 0


def build_parser():
    ap = argparse.ArgumentParser(description="Fetch and validate paper citations.")
    sub = ap.add_subparsers(dest="command", required=True)

    p_arxiv = sub.add_parser("arxiv", help="Search arXiv Atom API")
    p_arxiv.add_argument("query", nargs="?", default="", help="Keywords/phrases (AND-joined)")
    p_arxiv.add_argument(
        "--raw-query",
        default="",
        help='Explicit boolean arXiv search_query, e.g. all:"graph neural network" AND all:"benchmark"',
    )
    p_arxiv.add_argument("--author", help="Author filter")
    p_arxiv.add_argument("--category", help="arXiv category (e.g. cs.CV)")
    p_arxiv.add_argument("--max", type=int, default=10, help="Max results (default 10)")
    p_arxiv.add_argument("--sort", choices=("relevance", "date", "updated"), default="relevance")
    p_arxiv.add_argument("--delay", type=float, default=0.0, help="Polite pre-request delay seconds")
    p_arxiv.add_argument("--json", action="store_true")

    p_abib = sub.add_parser("arxiv-bib", help="Fetch version-pinned BibTeX by arXiv ID")
    p_abib.add_argument("ids", nargs="+", help="One or more arXiv IDs (e.g. 2503.06938v1)")
    p_abib.add_argument("--delay", type=float, default=0.0, help="Polite pre-request delay seconds")

    p_doi = sub.add_parser("doi", help="Fetch BibTeX by DOI (CrossRef primary with retraction checks)")
    p_doi.add_argument("dois", nargs="+", help="One or more DOIs (e.g. 10.1109/ACCESS.2021.3058219)")
    p_doi.add_argument("--delay", type=float, default=0.0, help="Polite delay between requests in seconds")
    p_doi.add_argument("--json", action="store_true")

    p_chk = sub.add_parser("check-bib", help="Offline validator for a .bib file")
    p_chk.add_argument("bib_file", help="Path to .bib file")
    p_chk.add_argument("--json", action="store_true")
    return ap


def main(argv=None):
    _configure_stdio()
    args = build_parser().parse_args(argv)
    dispatch = {
        "arxiv": cmd_arxiv,
        "arxiv-bib": cmd_arxiv_bib,
        "doi": cmd_doi,
        "check-bib": cmd_check_bib,
    }
    return dispatch[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
