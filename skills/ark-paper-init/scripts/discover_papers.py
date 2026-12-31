#!/usr/bin/env python3
"""Early-stage academic paper discovery via arXiv, OpenAlex, and Semantic Scholar APIs.

Pure Python 3 standard library (Windows, macOS, Linux).
Optional environment variables:
- S2_API_KEY for higher Semantic Scholar rate limits
- OPENALEX_EMAIL / OPENALEX_API_KEY for OpenAlex polite pool / higher rate limits
"""
import argparse
import difflib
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
USER_AGENT = "AcademicResearchKit/1.4 (https://github.com/dangtrannam/academic-research-kit)"
S2_BASE = "https://api.semanticscholar.org/graph/v1"
OPENALEX_BASE = "https://api.openalex.org"
WITHDRAWN_RE = re.compile(r"\b(?:withdrawn|retracted)\b", re.IGNORECASE)
WITHDRAWN_COMMENT_RE = re.compile(r"\b(?:withdrawn|retracted|misleading\s+results?)\b", re.IGNORECASE)
ARXIV_ID_EXTRACT_RE = re.compile(r"(?:arxiv\.org/(?:abs|pdf)/|10\.48550/arxiv\.)([0-9]{4}\.[0-9]{4,5}(?:v\d+)?)", re.IGNORECASE)
STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have",
        "in", "into", "is", "it", "its", "of", "on", "or", "our", "paper", "propose",
        "proposed", "study", "that", "the", "their", "this", "to", "towards", "under",
        "use", "using", "via", "we", "with", "within", "without",
    }
)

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


def _as_dict(value):
    return value if isinstance(value, dict) else {}


def normalize_s2_paper(raw):
    """Normalize a Semantic Scholar paper JSON object."""
    if not isinstance(raw, dict):
        return {}
    authors = [a.get("name", "") for a in (raw.get("authors") or []) if isinstance(a, dict) and a.get("name")]
    ext = _as_dict(raw.get("externalIds"))
    oa = _as_dict(raw.get("openAccessPdf"))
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
        "openAccessPdf": oa.get("url", ""),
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


def _openalex_headers():
    headers = {"Accept": "application/json"}
    email = os.environ.get("OPENALEX_EMAIL", "").strip()
    if email:
        headers["User-Agent"] = f"{USER_AGENT} (mailto:{email})"
    return headers


def reconstruct_openalex_abstract(inv_index):
    """Reconstruct plain-text abstract from OpenAlex abstract_inverted_index."""
    if not isinstance(inv_index, dict) or not inv_index:
        return ""
    pos_to_word = {}
    for word, positions in inv_index.items():
        if not isinstance(word, str) or not isinstance(positions, list):
            continue
        clean_word = word.strip()
        if not clean_word:
            continue
        for pos in positions:
            if isinstance(pos, int) and pos >= 0:
                pos_to_word[pos] = clean_word
    if not pos_to_word:
        return ""
    words = [pos_to_word[idx] for idx in sorted(pos_to_word)]
    return re.sub(r"\s+", " ", " ".join(words)).strip()


def _clean_doi(raw_doi):
    doi = (raw_doi or "").strip()
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi, flags=re.IGNORECASE)
    return doi


def normalize_openalex_work(raw):
    """Normalize an OpenAlex work JSON object to the standard discovery schema."""
    if not isinstance(raw, dict):
        return {}
    raw_id = (raw.get("id") or "").strip()
    openalex_id = raw_id.rsplit("/", 1)[-1] if "openalex.org/" in raw_id else raw_id
    title = re.sub(r"\s+", " ", (raw.get("display_name") or raw.get("title") or "").strip())

    authors = []
    for auth in raw.get("authorships") or []:
        if not isinstance(auth, dict):
            continue
        name = (_as_dict(auth.get("author")).get("display_name") or "").strip()
        if name:
            authors.append(name)

    primary_loc = _as_dict(raw.get("primary_location"))
    source_obj = _as_dict(primary_loc.get("source"))
    host_obj = _as_dict(raw.get("host_venue"))
    venue = (source_obj.get("display_name") or host_obj.get("display_name") or "").strip()

    ids_obj = _as_dict(raw.get("ids"))
    doi = _clean_doi(raw.get("doi") or ids_obj.get("doi") or "")

    arxiv_id = ""
    probe_strings = [raw.get("doi") or ""] + [str(v) for v in ids_obj.values() if v]
    for loc in raw.get("locations") or []:
        if isinstance(loc, dict):
            probe_strings.append(str(loc.get("landing_page_url") or ""))
            probe_strings.append(str(loc.get("pdf_url") or ""))
    for probe in probe_strings:
        m = ARXIV_ID_EXTRACT_RE.search(probe)
        if m:
            arxiv_id = m.group(1)
            break

    oa_obj = _as_dict(raw.get("open_access"))
    best_oa = _as_dict(raw.get("best_oa_location"))
    oa_pdf = (
        best_oa.get("pdf_url")
        or primary_loc.get("pdf_url")
        or oa_obj.get("oa_url")
        or ""
    ).strip()

    abstract = reconstruct_openalex_abstract(raw.get("abstract_inverted_index"))
    if not abstract and isinstance(raw.get("abstract"), str):
        abstract = re.sub(r"\s+", " ", raw["abstract"].strip())

    return {
        "openalex_id": openalex_id,
        "title": title,
        "authors": authors,
        "year": raw.get("publication_year"),
        "venue": venue,
        "citationCount": raw.get("cited_by_count"),
        "doi": doi,
        "arxiv_id": arxiv_id,
        "openAccessPdf": oa_pdf,
        "abstract": abstract,
    }


def _openalex_get_json(path, params=None, delay=0.0):
    if delay > 0:
        time.sleep(delay)
    query_params = dict(params or {})
    email = os.environ.get("OPENALEX_EMAIL", "").strip()
    api_key = os.environ.get("OPENALEX_API_KEY", "").strip()
    if email and "mailto" not in query_params:
        query_params["mailto"] = email
    if api_key and "api_key" not in query_params:
        query_params["api_key"] = api_key
    url = f"{OPENALEX_BASE}{path}"
    if query_params:
        url += "?" + urllib.parse.urlencode(query_params)
    text = _http_get(url, headers=_openalex_headers())
    return json.loads(text)


def _normalize_text_for_overlap(text):
    cleaned = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _keywords_from_normalized(norm_text):
    return {tok for tok in norm_text.split() if len(tok) >= 2 and tok not in STOPWORDS}


def _extract_keywords(text):
    return _keywords_from_normalized(_normalize_text_for_overlap(text))


def _jaccard_similarity(tokens_a, tokens_b):
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


def score_overlap(topic_text, paper):
    """Compute heuristic [0.0, 1.0] lexical + sequence similarity between topic and paper."""
    norm_topic = _normalize_text_for_overlap(topic_text)
    title = (paper.get("title") or "").strip()
    abstract = (paper.get("abstract") or paper.get("summary") or "").strip()
    norm_title = _normalize_text_for_overlap(title)
    norm_full = _normalize_text_for_overlap(f"{title} {abstract}")
    if not norm_topic or not norm_full:
        return 0.0

    kw_topic = _keywords_from_normalized(norm_topic)
    kw_title = _keywords_from_normalized(norm_title)
    kw_full = _keywords_from_normalized(norm_full)
    jaccard_score = max(
        _jaccard_similarity(kw_topic, kw_title),
        _jaccard_similarity(kw_topic, kw_full),
    )

    seq_title = difflib.SequenceMatcher(None, norm_topic, norm_title).ratio() if norm_title else 0.0
    clip_len = max(len(norm_topic) * 2, 160)
    seq_full = difflib.SequenceMatcher(None, norm_topic, norm_full[:clip_len]).ratio()
    seq_score = max(seq_title, seq_full)

    return round(min(1.0, max(0.0, 0.5 * jaccard_score + 0.5 * seq_score)), 3)


def assess_novelty(topic_text, candidates, top_k=5):
    """Score candidate works for overlap and return an inferred Stage-0 novelty summary."""
    scored = []
    for item in candidates:
        if not isinstance(item, dict) or not (item.get("title") or "").strip():
            continue
        sim = score_overlap(topic_text, item)
        scored.append(
            {
                "title": item.get("title", ""),
                "year": item.get("year"),
                "source": item.get("source", "unknown"),
                "similarity": sim,
                "openalex_id": item.get("openalex_id", ""),
                "arxiv_id": item.get("arxiv_id") or item.get("id", ""),
                "doi": item.get("doi", ""),
                "citationCount": item.get("citationCount"),
            }
        )
    scored.sort(key=lambda r: r["similarity"], reverse=True)
    if not scored:
        return {
            "query": topic_text,
            "status": "inferred",
            "caveat": "No candidate works returned; broaden query keywords before assessing overlap.",
            "candidate_count": 0,
            "max_similarity": 0.0,
            "novelty_score": None,
            "recommendation": "inconclusive",
            "top_matches": [],
        }

    max_sim = scored[0]["similarity"]
    novelty_score = round(1.0 - max_sim, 3)
    if max_sim < 0.45:
        recommendation = "go"
    elif max_sim < 0.75:
        recommendation = "differentiate"
    else:
        recommendation = "high-overlap"

    return {
        "query": topic_text,
        "status": "inferred",
        "caveat": "Heuristic Stage-0 pre-screen only; formal multi-round saturation belongs to ark-paper-lit.",
        "candidate_count": len(scored),
        "max_similarity": round(max_sim, 3),
        "novelty_score": novelty_score,
        "recommendation": recommendation,
        "top_matches": scored[:top_k],
    }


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
    if paper.get("openalex_id"):
        ids.append(f"OpenAlex:{paper['openalex_id']}")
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


def cmd_openalex(args):
    per_page = max(1, min(int(args.limit), 50))
    params = {"search": args.query, "per-page": str(per_page)}
    if args.year_min is not None:
        params["filter"] = f"from_publication_date:{int(args.year_min)}-01-01"
    sort_map = {
        "relevance": "relevance_score:desc",
        "citations": "cited_by_count:desc",
        "date": "publication_date:desc",
    }
    if args.sort in sort_map and args.sort != "relevance":
        params["sort"] = sort_map[args.sort]

    try:
        data = _openalex_get_json("/works", params=params, delay=args.delay)
    except Exception as exc:
        return _handle_http_error(exc, "OpenAlex")

    papers = [normalize_openalex_work(item) for item in (data.get("results") or [])]
    total = (data.get("meta") or {}).get("count")
    if args.json:
        print(json.dumps({"total": total, "papers": papers}, indent=2, ensure_ascii=False))
        return 0
    if not papers:
        print("No OpenAlex results found.")
        return 0
    print(f"Total matches: {total if total is not None else len(papers)} (showing {len(papers)}):\n")
    for i, p in enumerate(papers, 1):
        _print_s2_paper_line(i, p)
        if p.get("abstract"):
            print(f"   Abstract: {p['abstract'][:260]}{'...' if len(p['abstract']) > 260 else ''}")
        print()
    return 0


def cmd_novelty(args):
    candidates = []
    blocked_sources = []
    per_page = max(1, min(int(args.limit), 50))

    if args.source in ("openalex", "both"):
        oa_params = {"search": args.query, "per-page": str(per_page)}
        if args.year_min is not None:
            oa_params["filter"] = f"from_publication_date:{int(args.year_min)}-01-01"
        try:
            oa_data = _openalex_get_json("/works", params=oa_params, delay=args.delay)
            for raw in oa_data.get("results") or []:
                norm = normalize_openalex_work(raw)
                norm["source"] = "openalex"
                candidates.append(norm)
        except Exception as exc:
            _handle_http_error(exc, "OpenAlex")
            blocked_sources.append("openalex")

    if args.source in ("arxiv", "both"):
        if '"' in args.query:
            ax_q = build_arxiv_query(args.query)
        else:
            norm_tokens = [
                tok
                for tok in _normalize_text_for_overlap(args.query).split()
                if len(tok) >= 2 and tok not in STOPWORDS
            ][:8]
            ax_q = build_arxiv_query(" ".join(norm_tokens) or args.query)
        ax_params = {"search_query": ax_q, "max_results": str(per_page), "sortBy": "relevance", "sortOrder": "descending"}
        url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(ax_params)
        if args.delay > 0:
            time.sleep(args.delay)
        try:
            ax_parsed = parse_arxiv_atom(_http_get(url))
            for entry in ax_parsed.get("entries") or []:
                pub_year = int(entry["published"][:4]) if (entry.get("published") or "")[:4].isdigit() else None
                if args.year_min is not None and pub_year is not None and pub_year < int(args.year_min):
                    continue
                candidates.append(
                    {
                        "title": entry.get("title", ""),
                        "abstract": entry.get("summary", ""),
                        "year": pub_year,
                        "arxiv_id": entry.get("id", ""),
                        "doi": "",
                        "openalex_id": "",
                        "citationCount": None,
                        "source": "arxiv",
                    }
                )
        except Exception as exc:
            _handle_http_error(exc, "arXiv")
            blocked_sources.append("arxiv")

    requested_count = 2 if args.source == "both" else 1
    if len(blocked_sources) >= requested_count:
        return 1

    report = assess_novelty(args.query, candidates)
    if blocked_sources:
        report["blocked_sources"] = blocked_sources

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    score_disp = f"{report['novelty_score']:.3f}" if report["novelty_score"] is not None else "n/a"
    print(
        f"Novelty pre-screen [{report['status']}]: score={score_disp} "
        f"(max_similarity={report['max_similarity']:.3f}) -> {report['recommendation'].upper()}"
    )
    print(f"Candidates evaluated: {report['candidate_count']}")
    if blocked_sources:
        print(f"Warning: blocked sources: {', '.join(blocked_sources)}")
    print(f"Caveat: {report['caveat']}\n")
    for idx, match in enumerate(report["top_matches"], 1):
        id_tok = match.get("arxiv_id") or match.get("doi") or match.get("openalex_id") or "n/a"
        print(
            f"{idx}. [sim={match['similarity']:.3f}] {match['title']} "
            f"({match.get('year') or 'n/a'}, {match['source']}, {id_tok})"
        )
    return 0


def build_parser():
    ap = argparse.ArgumentParser(description="Discover academic papers via arXiv, OpenAlex, and Semantic Scholar.")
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

    p_oa = sub.add_parser("openalex", help="Search works via OpenAlex API (10,000 req/day free)")
    p_oa.add_argument("query", help="Search query string")
    p_oa.add_argument("--limit", type=int, default=10, help="Max results (default 10, capped at 50)")
    p_oa.add_argument("--year-min", type=int, default=None, help="Minimum publication year (e.g. 2022)")
    p_oa.add_argument("--sort", choices=("relevance", "citations", "date"), default="relevance")
    p_oa.add_argument("--delay", type=float, default=0.0)
    p_oa.add_argument("--json", action="store_true")

    p_nov = sub.add_parser("novelty", help="Heuristic Stage-0 overlap pre-screen against OpenAlex/arXiv")
    p_nov.add_argument("query", help="Proposed topic title or one-sentence hypothesis")
    p_nov.add_argument("--limit", type=int, default=10, help="Candidates per source (default 10, max 50)")
    p_nov.add_argument("--year-min", type=int, default=None, help="Minimum publication year (e.g. 2020)")
    p_nov.add_argument("--source", choices=("openalex", "arxiv", "both"), default="openalex")
    p_nov.add_argument("--delay", type=float, default=0.0)
    p_nov.add_argument("--json", action="store_true")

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
    dispatch = {
        "arxiv": cmd_arxiv,
        "openalex": cmd_openalex,
        "novelty": cmd_novelty,
        "s2-search": cmd_s2_search,
        "s2-paper": cmd_s2_paper,
        "s2-citations": lambda a: _cmd_s2_edges(a, "citations"),
        "s2-references": lambda a: _cmd_s2_edges(a, "references"),
        "s2-author": cmd_s2_author,
    }
    handler = dispatch.get(args.command)
    return handler(args) if handler else 1


if __name__ == "__main__":
    raise SystemExit(main())
