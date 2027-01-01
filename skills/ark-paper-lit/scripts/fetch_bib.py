#!/usr/bin/env python3
"""Programmatic paper search, BibTeX retrieval, offline .bib validation, and live citation verification.

Pure Python 3 standard library (Windows, macOS, Linux).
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
from pathlib import Path

ATOM_NS = {
    "a": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
    "opensearch": "http://a9.com/-/spec/opensearch/1.1/",
}
USER_AGENT = "AcademicResearchKit/1.5 (https://github.com/dangtrannam/academic-research-kit)"
PLACEHOLDER_KEY_RE = re.compile(r"(?:PLACEHOLDER|TODO|TBD|VERIFY)", re.IGNORECASE)
WITHDRAWN_SUMMARY_RE = re.compile(r"\b(?:withdrawn|retracted)\b", re.IGNORECASE)
WITHDRAWN_COMMENT_RE = re.compile(r"\b(?:withdrawn|retracted|misleading\s+results?)\b", re.IGNORECASE)
ARXIV_FIELD_ID_RE = re.compile(
    r"(?:arxiv(?:\.org/(?:abs|pdf)/|:)\s*|10\.48550/arxiv\.)([0-9]{4}\.[0-9]{4,5}(?:v\d+)?)",
    re.IGNORECASE,
)
BARE_ARXIV_ID_RE = re.compile(
    r"^([0-9]{4}\.[0-9]{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Z]{2})?/[0-9]{7}(?:v\d+)?)$",
    re.IGNORECASE,
)
DOI_URL_RE = re.compile(r"doi\.org/(10\.\d{4,9}/[^\s}]+)", re.IGNORECASE)
SKIP_ENTRY_TYPES = {"comment", "string", "preamble", "control", "xdata", "ieeetranbstctl"}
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


def _extract_crossref_title_and_year(message):
    title_list = message.get("title") or [""]
    title = re.sub(r"\s+", " ", str(title_list[0]).strip())
    year = ""
    for date_key in ("published-print", "published-online", "issued", "created"):
        parts = (message.get(date_key) or {}).get("date-parts") or []
        if parts and parts[0]:
            year = str(parts[0][0])
            break
    return title, year


def crossref_to_bibtex(message):
    """Convert a CrossRef /works/<doi> JSON 'message' dict into BibTeX."""
    doi = message.get("DOI", "")
    title, year = _extract_crossref_title_and_year(message)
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


def _parse_bib_field_values(body):
    """Extract lowercase field -> string value dictionary from a BibTeX entry body."""
    values = {}
    i, n = 0, len(body)
    while i < n:
        while i < n and body[i] in " \t\r\n,":
            i += 1
        if i >= n:
            break
        m = re.match(r"([A-Za-z][A-Za-z0-9_-]*)\s*=\s*", body[i:])
        if not m:
            next_comma = body.find(",", i)
            if next_comma == -1:
                break
            i = next_comma + 1
            continue
        field_name = m.group(1).lower()
        i += m.end()
        if i >= n:
            break
        if body[i] == "{":
            depth = 1
            start = i + 1
            i += 1
            escaped = False
            while i < n and depth > 0:
                ch = body[i]
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                i += 1
            raw_val = body[start : i - 1 if depth == 0 else i]
        elif body[i] == '"':
            start = i + 1
            i += 1
            depth = 0
            escaped = False
            while i < n:
                ch = body[i]
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == "{":
                    depth += 1
                elif ch == "}" and depth > 0:
                    depth -= 1
                elif ch == '"' and depth == 0:
                    i += 1
                    break
                i += 1
            raw_val = body[start : i - 1]
        else:
            start = i
            while i < n and body[i] not in ",\r\n":
                i += 1
            raw_val = body[start:i]
        values[field_name] = re.sub(r"\s+", " ", raw_val).strip()
    return values


def normalize_title_for_match(text):
    """Strip LaTeX accents/commands/braces, lowercase, and collapse punctuation."""
    if not text:
        return ""
    cleaned = re.sub(r"\\['\"^~=.uvHckbd]\{?([A-Za-z])\}?", r"\1", str(text))
    cleaned = re.sub(r"\\[a-zA-Z@]+\*?", " ", cleaned)
    cleaned = cleaned.replace("{", "").replace("}", "").replace("$", " ")
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def title_similarity(title_a, title_b):
    """Compute blended SequenceMatcher + token Jaccard similarity on LaTeX-normalized titles."""
    na = normalize_title_for_match(title_a)
    nb = normalize_title_for_match(title_b)
    if not na or not nb:
        return 0.0
    seq = difflib.SequenceMatcher(None, na, nb).ratio()
    ta, tb = set(na.split()), set(nb.split())
    jaccard = (len(ta & tb) / len(ta | tb)) if (ta and tb) else 0.0
    return round(0.5 * seq + 0.5 * jaccard, 4)


def _extract_arxiv_id_from_fields(fields):
    eprint = (fields.get("eprint") or "").strip()
    if eprint:
        clean_ep = re.sub(r"^arxiv:\s*", "", eprint, flags=re.IGNORECASE).strip()
        if BARE_ARXIV_ID_RE.match(clean_ep):
            return clean_ep
    for fname in ("eprint", "arxivid", "url", "note", "journal", "howpublished", "doi"):
        val = fields.get(fname) or ""
        m = ARXIV_FIELD_ID_RE.search(val)
        if m:
            return m.group(1)
    return ""


def _extract_doi_from_fields(fields):
    doi = (fields.get("doi") or "").strip()
    if doi:
        doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi, flags=re.IGNORECASE).strip()
        if not doi.lower().startswith("10.48550/arxiv."):
            return doi
    url = (fields.get("url") or "").strip()
    m = DOI_URL_RE.search(url)
    if m:
        cand = m.group(1).rstrip(".,;)")
        if not cand.lower().startswith("10.48550/arxiv."):
            return cand
    return ""


def _verify_via_arxiv_id(arxiv_id, delay=0.0):
    if delay > 0:
        time.sleep(delay)
    url = f"https://export.arxiv.org/api/query?id_list={urllib.parse.quote(arxiv_id)}"
    try:
        data = _http_get(url)
        parsed = parse_arxiv_atom(data)
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 404):
            return {"reachable": True, "found": False, "error": f"arXiv HTTP {exc.code}"}
        return {"reachable": False, "found": False, "error": f"arXiv HTTP {exc.code}"}
    except (urllib.error.URLError, TimeoutError, OSError, ET.ParseError) as exc:
        return {"reachable": False, "found": False, "error": f"arXiv error: {exc}"}

    entries = parsed.get("entries") or []
    if not entries:
        return {"reachable": True, "found": False, "error": "No arXiv entry for ID"}
    first = entries[0]
    alerts = []
    if first.get("withdrawn"):
        alerts.append("arXiv notice indicates paper is withdrawn or retracted")
    year_val = int(first["year"]) if str(first.get("year") or "").isdigit() else None
    return {
        "reachable": True,
        "found": True,
        "method": "arxiv_id",
        "title": first.get("title", ""),
        "year": year_val,
        "alerts": alerts,
    }


def _verify_via_crossref_doi(doi, delay=0.0):
    if delay > 0:
        time.sleep(delay)
    cr_url = f"https://api.crossref.org/works/{urllib.parse.quote(doi, safe='/')}"
    try:
        raw = _http_get(cr_url)
        payload = json.loads(raw.decode("utf-8", errors="replace"))
        message = payload["message"]
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {"reachable": True, "found": False, "error": "CrossRef DOI 404 not found"}
        return {"reachable": False, "found": False, "error": f"CrossRef HTTP {exc.code}"}
    except (urllib.error.URLError, TimeoutError, OSError, KeyError, json.JSONDecodeError) as exc:
        return {"reachable": False, "found": False, "error": f"CrossRef error: {exc}"}

    title, year_str = _extract_crossref_title_and_year(message)
    year_val = int(year_str) if year_str.isdigit() else None
    return {
        "reachable": True,
        "found": True,
        "method": "doi",
        "title": title,
        "year": year_val,
        "alerts": extract_crossref_alerts(message),
    }


def _verify_via_openalex_title(title, delay=0.0):
    if delay > 0:
        time.sleep(delay)
    params = {"search": title, "per-page": "3"}
    email = os.environ.get("OPENALEX_EMAIL", "").strip()
    api_key = os.environ.get("OPENALEX_API_KEY", "").strip()
    if email:
        params["mailto"] = email
    if api_key:
        params["api_key"] = api_key
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    try:
        raw = _http_get(url, headers={"Accept": "application/json"})
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        return {"reachable": False, "found": False, "error": f"OpenAlex HTTP {exc.code}"}
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {"reachable": False, "found": False, "error": f"OpenAlex error: {exc}"}

    results = payload.get("results") or []
    if not results:
        return {"reachable": True, "found": False, "method": "openalex_title", "title": "", "year": None, "alerts": []}

    best = None
    best_sim = -1.0
    for item in results:
        if not isinstance(item, dict):
            continue
        cand_title = re.sub(r"\s+", " ", (item.get("display_name") or item.get("title") or "").strip())
        sim = title_similarity(title, cand_title)
        if sim > best_sim:
            best_sim = sim
            alerts = ["OpenAlex marks work as retracted"] if item.get("is_retracted") else []
            pub_year = item.get("publication_year")
            best = {
                "reachable": True,
                "found": True,
                "method": "openalex_title",
                "title": cand_title,
                "year": int(pub_year) if isinstance(pub_year, int) else None,
                "sim": sim,
                "alerts": alerts,
            }
    if best is None:
        return {"reachable": True, "found": False, "method": "openalex_title", "title": "", "year": None, "alerts": []}
    return best


def _lookup_published_doi_via_openalex(title, delay=0.0):
    """Search OpenAlex by title for a peer-reviewed non-arXiv DOI matching an arXiv entry."""
    if not title:
        return None
    if delay > 0:
        time.sleep(delay)
    params = {"search": title, "per-page": "3"}
    email = os.environ.get("OPENALEX_EMAIL", "").strip()
    api_key = os.environ.get("OPENALEX_API_KEY", "").strip()
    if email:
        params["mailto"] = email
    if api_key:
        params["api_key"] = api_key
    url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
    try:
        raw = _http_get(url, headers={"Accept": "application/json"})
        payload = json.loads(raw.decode("utf-8", errors="replace"))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return None

    best_match = None
    best_sim = 0.0
    for item in payload.get("results") or []:
        if not isinstance(item, dict):
            continue
        raw_doi = str(item.get("doi") or "").strip()
        if not raw_doi:
            continue
        doi_clean = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", raw_doi, flags=re.IGNORECASE).strip()
        if not doi_clean or "10.48550/arxiv." in doi_clean.lower():
            continue
        cand_title = re.sub(r"\s+", " ", (item.get("display_name") or item.get("title") or "").strip())
        sim = title_similarity(title, cand_title)
        if sim >= 0.85 and sim > best_sim:
            best_sim = sim
            loc = item.get("primary_location") or {}
            src = loc.get("source") if isinstance(loc, dict) else None
            venue = ""
            if isinstance(src, dict) and src.get("display_name"):
                venue = str(src["display_name"]).strip()
            best_match = {"doi": doi_clean, "venue": venue, "sim": sim}
    return best_match


def _verification_result(
    line_no,
    key,
    status,
    method,
    similarity=None,
    matched_title="",
    matched_year=None,
    alerts=None,
):
    return {
        "line": line_no,
        "key": key,
        "status": status,
        "method": method,
        "similarity": similarity,
        "matched_title": matched_title,
        "matched_year": matched_year,
        "alerts": [] if alerts is None else alerts,
    }


def _evaluate_id_lookup(
    lookup_res,
    claimed_title,
    id_label,
    not_found_msg,
    fallback_error,
    id_mismatch_alerts,
    errors,
):
    if not lookup_res["reachable"]:
        errors.append(lookup_res.get("error", fallback_error))
        return False, None
    if not lookup_res["found"]:
        id_mismatch_alerts.append(not_found_msg)
        return True, None
    sim = title_similarity(claimed_title, lookup_res["title"]) if claimed_title else 1.0
    lookup_res["sim"] = sim
    if sim >= 0.50:
        return True, lookup_res
    id_mismatch_alerts.append(
        f"{id_label} resolved to a different title ('{lookup_res['title'][:80]}')"
    )
    return True, None


def verify_bib_entry(entry_tuple, delay=0.35, check_published=False):
    """Run 3-layer live metadata verification (arXiv ID -> CrossRef DOI -> OpenAlex title)."""
    line_no, entry_type, key, body, balanced_ok = entry_tuple
    if entry_type in SKIP_ENTRY_TYPES:
        return _verification_result(line_no, key or f"@{entry_type}", "SKIPPED", "skipped")
    if not balanced_ok:
        return _verification_result(
            line_no,
            key or entry_type,
            "SUSPICIOUS",
            "syntax_error",
            similarity=0.0,
            alerts=[f"Unbalanced delimiter in @{entry_type} entry"],
        )

    fields = _parse_bib_field_values(body)
    claimed_title = fields.get("title", "")
    year_digits = re.sub(r"\D+", "", fields.get("year", ""))[:4]
    claimed_year = int(year_digits) if len(year_digits) == 4 else None
    arxiv_id = _extract_arxiv_id_from_fields(fields)
    doi = _extract_doi_from_fields(fields)

    any_reachable = False
    attempted = 0
    errors = []
    id_mismatch_alerts = []
    chosen = None

    if arxiv_id:
        attempted += 1
        reached, chosen = _evaluate_id_lookup(
            _verify_via_arxiv_id(arxiv_id, delay=delay),
            claimed_title,
            id_label=f"arXiv:{arxiv_id}",
            not_found_msg=f"arXiv:{arxiv_id} not found on arXiv",
            fallback_error="arXiv unreachable",
            id_mismatch_alerts=id_mismatch_alerts,
            errors=errors,
        )
        any_reachable = any_reachable or reached

    if chosen is None and doi:
        attempted += 1
        reached, chosen = _evaluate_id_lookup(
            _verify_via_crossref_doi(doi, delay=delay),
            claimed_title,
            id_label=f"DOI {doi}",
            not_found_msg=f"DOI {doi} returned 404 on CrossRef",
            fallback_error="CrossRef unreachable",
            id_mismatch_alerts=id_mismatch_alerts,
            errors=errors,
        )
        any_reachable = any_reachable or reached

    if chosen is None and claimed_title:
        attempted += 1
        res_oa = _verify_via_openalex_title(claimed_title, delay=delay)
        if res_oa["reachable"]:
            any_reachable = True
            if res_oa["found"]:
                chosen = res_oa
        else:
            errors.append(res_oa.get("error", "OpenAlex unreachable"))

    if attempted == 0:
        return _verification_result(
            line_no,
            key,
            "HALLUCINATED",
            "none",
            similarity=0.0,
            alerts=["Entry lacks arXiv ID, DOI, and title"],
        )

    if not any_reachable:
        return _verification_result(line_no, key, "BLOCKED", "blocked", alerts=errors)

    if chosen is None and errors:
        return _verification_result(
            line_no,
            key,
            "BLOCKED",
            "blocked",
            alerts=id_mismatch_alerts + errors,
        )

    if chosen is None or chosen.get("sim", 0.0) < 0.50:
        sim_val = round(float(chosen["sim"]), 4) if chosen and "sim" in chosen else 0.0
        fallback_method = "arxiv_id" if arxiv_id else ("doi" if doi else "openalex_title")
        method = chosen.get("method", "openalex_title") if chosen else fallback_method
        return _verification_result(
            line_no,
            key,
            "HALLUCINATED",
            method,
            similarity=sim_val,
            matched_title=chosen.get("title", "") if chosen else "",
            matched_year=chosen.get("year") if chosen else None,
            alerts=id_mismatch_alerts,
        )

    sim_val = round(float(chosen["sim"]), 4)
    chosen_alerts = list(chosen.get("alerts") or [])
    alerts = list(id_mismatch_alerts) + chosen_alerts
    matched_year = chosen.get("year")
    year_mismatch = (
        claimed_year is not None
        and matched_year is not None
        and abs(claimed_year - matched_year) > 1
    )
    if year_mismatch:
        alerts.append(f"Year mismatch: bib={claimed_year} vs remote={matched_year}")

    has_critical_alert = (
        bool(id_mismatch_alerts)
        or year_mismatch
        or any(
            token in alert.lower()
            for alert in chosen_alerts
            for token in ("withdrawn", "retract", "update-to")
        )
    )
    status = "VERIFIED" if (sim_val >= 0.80 and not has_critical_alert) else "SUSPICIOUS"
    pub_doi = None
    if check_published and chosen.get("method") == "arxiv_id" and claimed_title:
        pub = _lookup_published_doi_via_openalex(claimed_title, delay=delay)
        if pub:
            pub_doi = pub["doi"]
            venue_suffix = f" ({pub['venue']})" if pub.get("venue") else ""
            alerts.append(f"Published DOI available: {pub_doi}{venue_suffix}")
    rec = _verification_result(
        line_no,
        key,
        status,
        chosen["method"],
        similarity=sim_val,
        matched_title=chosen.get("title", ""),
        matched_year=matched_year,
        alerts=alerts,
    )
    if pub_doi:
        rec["published_doi"] = pub_doi
    return rec


def verify_bib_text(text, delay=0.35, check_published=False):
    """Run live 3-layer verification over all entries in a .bib text string."""
    raw_entries = _split_bib_entries(text)
    results = []
    counts = {"VERIFIED": 0, "SUSPICIOUS": 0, "HALLUCINATED": 0, "BLOCKED": 0, "SKIPPED": 0}
    first_live = True
    for entry_tuple in raw_entries:
        entry_delay = 0.0 if (first_live or entry_tuple[1] in SKIP_ENTRY_TYPES) else delay
        if entry_tuple[1] not in SKIP_ENTRY_TYPES:
            first_live = False
        rec = verify_bib_entry(entry_tuple, delay=entry_delay, check_published=check_published)
        results.append(rec)
        counts[rec["status"]] = counts.get(rec["status"], 0) + 1

    total = len(results)
    denom = total - counts["SKIPPED"] - counts["BLOCKED"]
    integrity_score = round(counts["VERIFIED"] / denom, 4) if denom > 0 else None
    return {
        "total": total,
        "verified": counts["VERIFIED"],
        "suspicious": counts["SUSPICIOUS"],
        "hallucinated": counts["HALLUCINATED"],
        "blocked": counts["BLOCKED"],
        "skipped": counts["SKIPPED"],
        "integrity_score": integrity_score,
        "entries": results,
    }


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
        title, year = _extract_crossref_title_and_year(message)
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


def cmd_verify_bib(args):
    bib_path = Path(args.bib_file)
    if not bib_path.is_file():
        print(f"File not found: {bib_path}", file=sys.stderr)
        return 2
    text = bib_path.read_text(encoding="utf-8", errors="replace")
    report = verify_bib_text(text, delay=args.delay, check_published=args.check_published)
    report["file"] = str(bib_path)
    exit_code = 1 if (args.fail_on_hallucinated and report["hallucinated"] > 0) else 0

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return exit_code

    score_str = f"{report['integrity_score']:.2%}" if report["integrity_score"] is not None else "n/a (all blocked/skipped)"
    print(
        f"Live-verified {report['total']} entries in {bib_path}: "
        f"VERIFIED={report['verified']} SUSPICIOUS={report['suspicious']} "
        f"HALLUCINATED={report['hallucinated']} BLOCKED={report['blocked']} "
        f"SKIPPED={report['skipped']} | integrity_score={score_str}"
    )
    if report["blocked"] > 0:
        print("WARNING: One or more entries were BLOCKED by rate limits or network errors (not counted as hallucinated).")
    for rec in report["entries"]:
        if rec["status"] == "SKIPPED":
            continue
        sim_str = f"sim={rec['similarity']:.2f}" if rec["similarity"] is not None else "sim=n/a"
        alert_str = f" | alerts: {'; '.join(rec['alerts'])}" if rec["alerts"] else ""
        print(
            f"  [{rec['status']}] line {rec['line']} {rec['key']} "
            f"(via {rec['method']}, {sim_str}){alert_str}"
        )
    return exit_code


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

    p_vbib = sub.add_parser(
        "verify-bib",
        help="Live 3-layer metadata verification (arXiv ID -> CrossRef DOI -> OpenAlex title)",
    )
    p_vbib.add_argument("bib_file", help="Path to .bib file")
    p_vbib.add_argument("--delay", type=float, default=0.35, help="Polite inter-entry delay seconds (default 0.35)")
    p_vbib.add_argument(
        "--check-published",
        action="store_true",
        help="For verified arXiv entries, query OpenAlex to surface any peer-reviewed published DOI",
    )
    p_vbib.add_argument("--fail-on-hallucinated", action="store_true", help="Exit 1 when hallucinated > 0")
    p_vbib.add_argument("--json", action="store_true")
    return ap


def main(argv=None):
    _configure_stdio()
    args = build_parser().parse_args(argv)
    dispatch = {
        "arxiv": cmd_arxiv,
        "arxiv-bib": cmd_arxiv_bib,
        "doi": cmd_doi,
        "check-bib": cmd_check_bib,
        "verify-bib": cmd_verify_bib,
    }
    return dispatch[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
