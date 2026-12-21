#!/usr/bin/env python3
"""Programmatic paper search, BibTeX retrieval, and offline .bib validation.

Pure Python 3 standard library (Windows, macOS, Linux).
"""
import argparse
import json
import re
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
USER_AGENT = "ResearchKit/1.0 (GAS_project; mailto:maintainers@example.invalid)"
PLACEHOLDER_KEY_RE = re.compile(r"(?:PLACEHOLDER|TODO|TBD|VERIFY)", re.IGNORECASE)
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
        published = pub_el.text.strip()[:10] if pub_el is not None and pub_el.text else ""
        updated = upd_el.text.strip()[:10] if upd_el is not None and upd_el.text else ""
        withdrawn = bool(re.search(r"\b(?:withdrawn|retracted)\b", summary, re.IGNORECASE))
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
    lines = [
        f"@article{{{key},",
        f"  title         = {{{{{entry.get('title', '')}}}}},",
        f"  author        = {{{author_field}}},",
        f"  year          = {{{year}}},",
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
    return {"errors": errors, "warnings": warnings, "entry_count": checked_count}


def cmd_arxiv(args):
    parts = []
    if args.query:
        parts.append(f"all:{urllib.parse.quote(args.query)}")
    if args.author:
        parts.append(f"au:{urllib.parse.quote(args.author)}")
    if args.category:
        parts.append(f"cat:{urllib.parse.quote(args.category)}")
    if not parts:
        print("Error: provide a query, --author, or --category", file=sys.stderr)
        return 2
    sort_map = {"relevance": "relevance", "date": "submittedDate", "updated": "lastUpdatedDate"}
    params = {
        "search_query": "+AND+".join(parts),
        "max_results": str(args.max),
        "sortBy": sort_map[args.sort],
        "sortOrder": "descending",
    }
    url = "https://export.arxiv.org/api/query?" + "&".join(f"{k}={v}" for k, v in params.items())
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
        blocks.append(entry_to_bibtex(entry))
    print("\n\n".join(blocks))
    return 0


def cmd_doi(args):
    doi = args.doi.strip()
    doi_url = f"https://doi.org/{urllib.parse.quote(doi, safe='/')}"
    try:
        raw = _http_get(doi_url, headers={"Accept": "application/x-bibtex"})
        text = raw.decode("utf-8", errors="replace").strip()
        if text.startswith("@"):
            print(text)
            return 0
    except (urllib.error.HTTPError, urllib.error.URLError):
        pass

    cr_url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='/')}"
    try:
        raw = _http_get(cr_url)
        payload = json.loads(raw.decode("utf-8"))
        print(crossref_to_bibtex(payload["message"]))
        return 0
    except (urllib.error.HTTPError, urllib.error.URLError, KeyError, json.JSONDecodeError) as exc:
        print(f"DOI lookup failed for '{doi}': {exc}", file=sys.stderr)
        return 1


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
    p_arxiv.add_argument("query", nargs="?", default="", help="Keywords for all: query")
    p_arxiv.add_argument("--author", help="Author filter")
    p_arxiv.add_argument("--category", help="arXiv category (e.g. cs.CV)")
    p_arxiv.add_argument("--max", type=int, default=10, help="Max results (default 10)")
    p_arxiv.add_argument("--sort", choices=("relevance", "date", "updated"), default="relevance")
    p_arxiv.add_argument("--delay", type=float, default=0.0, help="Polite pre-request delay seconds")
    p_arxiv.add_argument("--json", action="store_true")

    p_abib = sub.add_parser("arxiv-bib", help="Fetch version-pinned BibTeX by arXiv ID")
    p_abib.add_argument("ids", nargs="+", help="One or more arXiv IDs (e.g. 2503.06938v1)")
    p_abib.add_argument("--delay", type=float, default=0.0, help="Polite pre-request delay seconds")

    p_doi = sub.add_parser("doi", help="Fetch BibTeX by DOI (with CrossRef fallback)")
    p_doi.add_argument("doi", help="DOI string (e.g. 10.1109/ACCESS.2021.3095676)")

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
