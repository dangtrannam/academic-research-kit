#!/usr/bin/env python3
"""Early-stage academic paper discovery via arXiv Atom API and Semantic Scholar Graph API.

Pure Python 3 standard library (Windows, macOS, Linux).
Optional environment variable: S2_API_KEY for higher Semantic Scholar rate limits.
"""
import argparse
import json
import os
import re
import shlex
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ATOM_NS = {
    "a": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
}
USER_AGENT = "AcademicResearchKit/1.3 (https://github.com/dangtrannam/academic-research-kit)"
S2_BASE = "https://api.semanticscholar.org/graph/v1"
WITHDRAWN_RE = re.compile(r"\b(?:withdrawn|retracted)\b", re.IGNORECASE)
WITHDRAWN_COMMENT_RE = re.compile(r"\b(?:withdrawn|retracted|misleading\s+results?)\b", re.IGNORECASE)

S2_PAPER_FIELDS = (
    "paperId,title,authors,year,venue,citationCount,referenceCount,"
    "influentialCitationCount,isOpenAccess,openAccessPdf,externalIds,abstract"
)
S2_EDGE_FIELDS = (
    "paperId,title,authors,year,venue,citationCount,influentialCitationCount,externalIds"
)
S2_AUTHOR_FIELDS = "authorId,name,affiliations,paperCount,citationCount,hIndex"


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
        return resp.read().decode("utf-8", errors="replace")


def _s2_headers():
    headers = {"Accept": "application/json"}
    api_key = os.environ.get("S2_API_KEY", "").strip()
    if api_key:
        headers["x-api-key"] = api_key
    return headers


def build_arxiv_query(query="", author="", category="", raw_query=""):
    """Build a valid arXiv Atom search_query string."""
    parts = []
    if raw_query:
        parts.append(f"({raw_query.strip()})" if (author or category) else raw_query.strip())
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
        author = author.strip()
        parts.append(f'au:"{author}"' if " " in author else f"au:{author}")
    if category:
        parts.append(f"cat:{category.strip()}")
    return " AND ".join(parts)


def parse_arxiv_atom(xml_text):
    """Parse arXiv Atom XML into normalized discovery dicts."""
    root = ET.fromstring(xml_text)
    total_el = root.find("opensearch:totalResults", ATOM_NS)
    total = int(total_el.text) if total_el is not None and (total_el.text or "").isdigit() else None
    results = []
    for entry in root.findall("a:entry", ATOM_NS):
        raw_id = (entry.findtext("a:id", "", ATOM_NS) or "").strip()
        versioned_id = raw_id.split("/abs/")[-1] if "/abs/" in raw_id else raw_id
        base_id = re.sub(r"v\d+$", "", versioned_id)
        title = re.sub(r"\s+", " ", (entry.findtext("a:title", "", ATOM_NS) or "").strip())
        summary = re.sub(r"\s+", " ", (entry.findtext("a:summary", "", ATOM_NS) or "").strip())
        comment = re.sub(r"\s+", " ", (entry.findtext("arxiv:comment", "", ATOM_NS) or "").strip())
        journal_ref = re.sub(r"\s+", " ", (entry.findtext("arxiv:journal_ref", "", ATOM_NS) or "").strip())
        published = (entry.findtext("a:published", "", ATOM_NS) or "").strip()[:10]
        updated = (entry.findtext("a:updated", "", ATOM_NS) or "").strip()[:10]
        authors = [
            (a.findtext("a:name", "", ATOM_NS) or "").strip()
            for a in entry.findall("a:author", ATOM_NS)
            if (a.findtext("a:name", "", ATOM_NS) or "").strip()
        ]
        categories = [c.get("term", "") for c in entry.findall("a:category", ATOM_NS) if c.get("term")]
        withdrawn = bool(WITHDRAWN_RE.search(summary) or WITHDRAWN_COMMENT_RE.search(comment))
        results.append(
            {
                "id": versioned_id,
                "base_id": base_id,
                "title": title,
                "authors": authors,
                "published": published,
                "updated": updated,
                "categories": categories,
                "comment": comment,
                "journal_ref": journal_ref,
                "withdrawn": withdrawn,
                "summary": summary,
                "abs_url": f"https://arxiv.org/abs/{versioned_id}" if versioned_id else "",
                "pdf_url": f"https://arxiv.org/pdf/{versioned_id}" if versioned_id else "",
            }
        )
    return {"total": total, "entries": results}


def normalize_s2_paper(raw):
    """Normalize a Semantic Scholar paper JSON object."""
    if not isinstance(raw, dict):
        return {}
    authors = [a.get("name", "") for a in (raw.get("authors") or []) if isinstance(a, dict) and a.get("name")]
    ext = raw.get("externalIds") or {}
    oa = raw.get("openAccessPdf") or {}
    return {
        "paperId": raw.get("paperId", ""),
        "title": (raw.get("title") or "").strip(),
        "authors": authors,
        "year": raw.get("year"),
        "venue": (raw.get("venue") or "").strip(),
        "citationCount": raw.get("citationCount"),
        "influentialCitationCount": raw.get("influentialCitationCount"),
        "referenceCount": raw.get("referenceCount"),
        "arxiv_id": ext.get("ArXiv", ""),
        "doi": ext.get("DOI", ""),
        "openAccessPdf": oa.get("url", "") if isinstance(oa, dict) else "",
        "abstract": re.sub(r"\s+", " ", (raw.get("abstract") or "").strip()),
    }


def _s2_get_json(path, params=None, delay=0.0):
    if delay > 0:
        time.sleep(delay)
    url = f"{S2_BASE}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    text = _http_get(url, headers=_s2_headers())
    return json.loads(text)


def _format_authors(authors, limit=5):
    if not authors:
        return "Unknown"
    if len(authors) <= limit:
        return ", ".join(authors)
    return ", ".join(authors[:limit]) + f" (+{len(authors) - limit} more)"


def _print_s2_paper_line(idx, paper):
    ids = []
    if paper.get("arxiv_id"):
        ids.append(f"arXiv:{paper['arxiv_id']}")
    if paper.get("doi"):
        ids.append(f"DOI:{paper['doi']}")
    id_str = " | ".join(ids) if ids else paper.get("paperId", "")
    cites = paper.get("citationCount")
    infl = paper.get("influentialCitationCount")
    cite_str = f"Citations: {cites}" + (f" (influential: {infl})" if infl is not None else "")
    venue = f" | {paper['venue']}" if paper.get("venue") else ""
    print(f"{idx}. {paper.get('title') or '(untitled)'} ({paper.get('year') or 'n/a'}{venue})")
    print(f"   Authors: {_format_authors(paper.get('authors') or [])}")
    print(f"   {cite_str} | {id_str}")
    if paper.get("openAccessPdf"):
        print(f"   PDF: {paper['openAccessPdf']}")


def _handle_http_error(exc, source):
    if isinstance(exc, urllib.error.HTTPError):
        status = "blocked (rate limited HTTP 429)" if exc.code == 429 else f"blocked (HTTP {exc.code})"
        print(f"[ERROR] {source}: {status} — {exc.reason}", file=sys.stderr)
    else:
        print(f"[ERROR] {source}: blocked ({exc})", file=sys.stderr)
    return 1


def cmd_arxiv(args):
    if args.delay > 0:
        time.sleep(args.delay)
    sort_map = {"relevance": "relevance", "date": "submittedDate", "updated": "lastUpdatedDate"}
    params = {"max_results": str(args.max), "sortBy": sort_map[args.sort], "sortOrder": "descending"}
    if args.id:
        params["id_list"] = args.id.strip()
    else:
        q = build_arxiv_query(args.query, args.author or "", args.category or "", args.raw_query or "")
        if not q:
            print("Provide a query, --raw-query, --author, --category, or --id.", file=sys.stderr)
            return 2
        params["search_query"] = q
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params)
    try:
        parsed = parse_arxiv_atom(_http_get(url))
    except Exception as exc:
        return _handle_http_error(exc, "arXiv")

    if args.json:
        print(json.dumps(parsed, indent=2, ensure_ascii=False))
        return 0

    entries = parsed["entries"]
    if not entries:
        print("No arXiv entries found.")
        return 0
    if parsed["total"] is not None:
        print(f"Found {parsed['total']} results (showing {len(entries)}):\n")
    for i, e in enumerate(entries, 1):
        flag = " [WITHDRAWN]" if e["withdrawn"] else ""
        print(f"{i}. [{e['id']}] {e['title']}{flag}")
        print(f"   Authors: {_format_authors(e['authors'])}")
        print(f"   Published: {e['published']} | Updated: {e['updated']} | Categories: {', '.join(e['categories'])}")
        if e["journal_ref"]:
            print(f"   Journal Ref: {e['journal_ref']}")
        if e["comment"]:
            print(f"   Comment: {e['comment'][:180]}")
        print(f"   Abstract: {e['summary'][:260]}{'...' if len(e['summary']) > 260 else ''}")
        print(f"   Links: {e['abs_url']} | {e['pdf_url']}\n")
    return 0


def cmd_s2_search(args):
    params = {"query": args.query, "limit": str(args.limit), "fields": S2_PAPER_FIELDS}
    if args.year:
        params["year"] = args.year
    try:
        data = _s2_get_json("/paper/search", params=params, delay=args.delay)
    except Exception as exc:
        return _handle_http_error(exc, "Semantic Scholar")

    papers = [normalize_s2_paper(item) for item in (data.get("data") or [])]
    if args.json:
        print(json.dumps({"total": data.get("total"), "papers": papers}, indent=2, ensure_ascii=False))
        return 0
    if not papers:
        print("No Semantic Scholar results found.")
        return 0
    print(f"Total matches: {data.get('total', len(papers))} (showing {len(papers)}):\n")
    for i, p in enumerate(papers, 1):
        _print_s2_paper_line(i, p)
        print()
    return 0


def cmd_s2_paper(args):
    encoded_id = urllib.parse.quote(args.paper_id.strip(), safe=":")
    try:
        raw = _s2_get_json(f"/paper/{encoded_id}", params={"fields": S2_PAPER_FIELDS}, delay=args.delay)
    except Exception as exc:
        return _handle_http_error(exc, "Semantic Scholar")

    paper = normalize_s2_paper(raw)
    if args.json:
        print(json.dumps(paper, indent=2, ensure_ascii=False))
        return 0
    _print_s2_paper_line(1, paper)
    if paper.get("referenceCount") is not None:
        print(f"   References: {paper['referenceCount']}")
    if paper.get("abstract"):
        print(f"   Abstract: {paper['abstract'][:400]}{'...' if len(paper['abstract']) > 400 else ''}")
    return 0


def _cmd_s2_edges(args, edge_type):
    encoded_id = urllib.parse.quote(args.paper_id.strip(), safe=":")
    nested_key = "citingPaper" if edge_type == "citations" else "citedPaper"
    try:
        data = _s2_get_json(
            f"/paper/{encoded_id}/{edge_type}",
            params={"fields": S2_EDGE_FIELDS, "limit": str(args.limit)},
            delay=args.delay,
        )
    except Exception as exc:
        return _handle_http_error(exc, "Semantic Scholar")

    papers = [
        normalize_s2_paper(row.get(nested_key) or {})
        for row in (data.get("data") or [])
        if isinstance(row, dict) and row.get(nested_key)
    ]
    if args.json:
        print(json.dumps({"edge_type": edge_type, "papers": papers}, indent=2, ensure_ascii=False))
        return 0
    if not papers:
        print(f"No {edge_type} found.")
        return 0
    for i, p in enumerate(papers, 1):
        _print_s2_paper_line(i, p)
        print()
    return 0


def cmd_s2_author(args):
    try:
        data = _s2_get_json(
            "/author/search",
            params={"query": args.query, "limit": str(args.limit), "fields": S2_AUTHOR_FIELDS},
            delay=args.delay,
        )
    except Exception as exc:
        return _handle_http_error(exc, "Semantic Scholar")

    authors = data.get("data") or []
    if args.json:
        print(json.dumps({"authors": authors}, indent=2, ensure_ascii=False))
        return 0
    if not authors:
        print("No authors found.")
        return 0
    for i, a in enumerate(authors, 1):
        affs = ", ".join(a.get("affiliations") or [])
        aff_str = f" | {affs}" if affs else ""
        print(f"{i}. {a.get('name', 'Unknown')} (ID: {a.get('authorId', '')}{aff_str})")
        print(
            f"   h-index: {a.get('hIndex', 'n/a')} | Citations: {a.get('citationCount', 'n/a')} | "
            f"Papers: {a.get('paperCount', 'n/a')}\n"
        )
    return 0


def build_parser():
    ap = argparse.ArgumentParser(description="Discover academic papers via arXiv and Semantic Scholar.")
    sub = ap.add_subparsers(dest="command", required=True)

    p_ax = sub.add_parser("arxiv", help="Search or fetch papers from arXiv Atom API")
    p_ax.add_argument("query", nargs="?", default="", help="Keywords/phrases (AND-joined)")
    p_ax.add_argument("--raw-query", default="", help='Explicit boolean arXiv query, e.g. all:"graph neural network"')
    p_ax.add_argument("--author", help="Author filter")
    p_ax.add_argument("--category", help="arXiv category (e.g. cs.LG, cs.CV)")
    p_ax.add_argument("--id", help="Comma-separated arXiv IDs (e.g. 2402.03300,2401.12345)")
    p_ax.add_argument("--max", type=int, default=10, help="Max results (default 10)")
    p_ax.add_argument("--sort", choices=("relevance", "date", "updated"), default="relevance")
    p_ax.add_argument("--delay", type=float, default=0.0, help="Polite pre-request delay seconds")
    p_ax.add_argument("--json", action="store_true")

    p_s2s = sub.add_parser("s2-search", help="Search papers via Semantic Scholar Graph API")
    p_s2s.add_argument("query", help="Search query string")
    p_s2s.add_argument("--limit", type=int, default=10, help="Max results (default 10)")
    p_s2s.add_argument("--year", help="Year or range filter (e.g. 2024 or 2023-2026)")
    p_s2s.add_argument("--delay", type=float, default=0.0)
    p_s2s.add_argument("--json", action="store_true")

    p_s2p = sub.add_parser("s2-paper", help="Get paper details and citation counts from Semantic Scholar")
    p_s2p.add_argument("paper_id", help="Semantic Scholar ID, arXiv:ID, or DOI:...")
    p_s2p.add_argument("--delay", type=float, default=0.0)
    p_s2p.add_argument("--json", action="store_true")

    p_s2c = sub.add_parser("s2-citations", help="List papers citing a given paper via Semantic Scholar")
    p_s2c.add_argument("paper_id", help="Semantic Scholar ID, arXiv:ID, or DOI:...")
    p_s2c.add_argument("--limit", type=int, default=10)
    p_s2c.add_argument("--delay", type=float, default=0.0)
    p_s2c.add_argument("--json", action="store_true")

    p_s2r = sub.add_parser("s2-references", help="List papers referenced by a given paper via Semantic Scholar")
    p_s2r.add_argument("paper_id", help="Semantic Scholar ID, arXiv:ID, or DOI:...")
    p_s2r.add_argument("--limit", type=int, default=10)
    p_s2r.add_argument("--delay", type=float, default=0.0)
    p_s2r.add_argument("--json", action="store_true")

    p_s2a = sub.add_parser("s2-author", help="Search author profiles and h-index via Semantic Scholar")
    p_s2a.add_argument("query", help="Author name")
    p_s2a.add_argument("--limit", type=int, default=5)
    p_s2a.add_argument("--delay", type=float, default=0.0)
    p_s2a.add_argument("--json", action="store_true")

    return ap


def main(argv=None):
    _configure_stdio()
    args = build_parser().parse_args(argv)
    if args.command == "arxiv":
        return cmd_arxiv(args)
    if args.command == "s2-search":
        return cmd_s2_search(args)
    if args.command == "s2-paper":
        return cmd_s2_paper(args)
    if args.command == "s2-citations":
        return _cmd_s2_edges(args, "citations")
    if args.command == "s2-references":
        return _cmd_s2_edges(args, "references")
    if args.command == "s2-author":
        return cmd_s2_author(args)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
