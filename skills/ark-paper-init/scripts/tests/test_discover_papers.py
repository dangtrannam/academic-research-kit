import io
import json
import sys
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import discover_papers  # noqa: E402

SAMPLE_ARXIV_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:arxiv="http://arxiv.org/schemas/atom"
      xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
  <opensearch:totalResults>42</opensearch:totalResults>
  <entry>
    <id>http://arxiv.org/abs/2503.06938v2</id>
    <published>2025-03-10T12:00:00Z</published>
    <updated>2025-03-14T12:00:00Z</updated>
    <title>Benchmarking Graph Models Under Group-Disjoint Splits</title>
    <summary>We evaluate graph neural networks under strict subject-disjoint splits.</summary>
    <author><name>Jane Doe</name></author>
    <author><name>John Smith</name></author>
    <arxiv:comment>Accepted at IEEE ICASSP 2025</arxiv:comment>
    <arxiv:journal_ref>IEEE Trans. Signal Process. 2025</arxiv:journal_ref>
    <category term="cs.LG"/>
    <category term="cs.CV"/>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2501.00001v1</id>
    <published>2025-01-02T00:00:00Z</published>
    <updated>2025-01-05T00:00:00Z</updated>
    <title>Flawed Paper</title>
    <summary>This paper has been withdrawn by the authors due to a bug.</summary>
    <author><name>Alex Roe</name></author>
    <category term="cs.AI"/>
  </entry>
</feed>
"""


class TestDiscoverPapers(unittest.TestCase):
    def test_build_arxiv_query_tokens_phrases_and_filters(self):
        q = discover_papers.build_arxiv_query(
            '"graph neural network" benchmark',
            author="Jane Doe",
            category="cs.LG",
        )
        self.assertEqual(q, 'all:"graph neural network" AND all:benchmark AND au:"Jane Doe" AND cat:cs.LG')

        q_raw = discover_papers.build_arxiv_query(
            raw_query='all:"graph" OR all:"transformer"',
            category="cs.AI",
        )
        self.assertEqual(q_raw, '(all:"graph" OR all:"transformer") AND cat:cs.AI')

    def test_parse_arxiv_atom_extracts_versioned_ids_and_withdrawal(self):
        parsed = discover_papers.parse_arxiv_atom(SAMPLE_ARXIV_ATOM)
        self.assertEqual(parsed["total"], 42)
        self.assertEqual(len(parsed["entries"]), 2)
        e0, e1 = parsed["entries"]
        self.assertEqual(e0["id"], "2503.06938v2")
        self.assertEqual(e0["base_id"], "2503.06938")
        self.assertFalse(e0["withdrawn"])
        self.assertEqual(e0["journal_ref"], "IEEE Trans. Signal Process. 2025")
        self.assertEqual(e0["categories"], ["cs.LG", "cs.CV"])
        self.assertTrue(e1["withdrawn"])

    def test_normalize_s2_paper_and_cli_search(self):
        payload = {
            "total": 1,
            "data": [
                {
                    "paperId": "abc123",
                    "title": "Graph Benchmark Study",
                    "authors": [{"name": "Jane Doe"}, {"name": "John Smith"}],
                    "year": 2025,
                    "venue": "ICLR",
                    "citationCount": 55,
                    "influentialCitationCount": 9,
                    "referenceCount": 34,
                    "externalIds": {"ArXiv": "2503.06938", "DOI": "10.1000/test"},
                    "openAccessPdf": {"url": "https://arxiv.org/pdf/2503.06938"},
                    "abstract": "A clean study.",
                }
            ],
        }
        buf = io.StringIO()
        with mock.patch.object(discover_papers, "_http_get", return_value=json.dumps(payload)):
            with redirect_stdout(buf):
                rc = discover_papers.main(["s2-search", "graph benchmark", "--json"])
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertEqual(out["total"], 1)
        self.assertEqual(out["papers"][0]["arxiv_id"], "2503.06938")
        self.assertEqual(out["papers"][0]["influentialCitationCount"], 9)

    def test_s2_citations_and_references_cli(self):
        cites_payload = {
            "data": [
                {
                    "citingPaper": {
                        "paperId": "p1",
                        "title": "Follow-up Study",
                        "authors": [{"name": "Ada Lovelace"}],
                        "year": 2026,
                        "venue": "NeurIPS",
                        "citationCount": 12,
                        "influentialCitationCount": 3,
                        "externalIds": {"ArXiv": "2601.00010"},
                    }
                }
            ]
        }
        buf = io.StringIO()
        with mock.patch.object(discover_papers, "_http_get", return_value=json.dumps(cites_payload)):
            with redirect_stdout(buf):
                rc = discover_papers.main(["s2-citations", "arXiv:2503.06938", "--json"])
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertEqual(out["edge_type"], "citations")
        self.assertEqual(out["papers"][0]["title"], "Follow-up Study")

    def test_s2_author_and_http_429_blocked_error(self):
        author_payload = {
            "data": [
                {
                    "authorId": "42",
                    "name": "Jane Doe",
                    "affiliations": ["Example University"],
                    "paperCount": 80,
                    "citationCount": 4200,
                    "hIndex": 31,
                }
            ]
        }
        buf = io.StringIO()
        with mock.patch.object(discover_papers, "_http_get", return_value=json.dumps(author_payload)):
            with redirect_stdout(buf):
                rc = discover_papers.main(["s2-author", "Jane Doe"])
        self.assertEqual(rc, 0)
        self.assertIn("h-index: 31", buf.getvalue())

        err_buf = io.StringIO()
        http_429 = urllib.error.HTTPError("https://api.semanticscholar.org", 429, "Too Many Requests", {}, None)
        with mock.patch.object(discover_papers, "_http_get", side_effect=http_429):
            with redirect_stderr(err_buf):
                rc = discover_papers.main(["s2-paper", "arXiv:2503.06938"])
        self.assertEqual(rc, 1)
        self.assertIn("blocked (rate limited HTTP 429)", err_buf.getvalue())


if __name__ == "__main__":
    unittest.main()
