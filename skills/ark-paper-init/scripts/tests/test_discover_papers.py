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

    def test_reconstruct_openalex_abstract_and_normalization(self):
        self.assertEqual(discover_papers.reconstruct_openalex_abstract(None), "")
        self.assertEqual(discover_papers.reconstruct_openalex_abstract({}), "")
        inv = {"Graph": [0], "models": [1, 4], "generalize": [2], "across": [3]}
        self.assertEqual(
            discover_papers.reconstruct_openalex_abstract(inv),
            "Graph models generalize across models",
        )

        work = {
            "id": "https://openalex.org/W4391234567",
            "display_name": "Subject-Disjoint Fall Detection Benchmark",
            "authorships": [
                {"author": {"display_name": "Jane Doe"}},
                {"author": {"display_name": "John Smith"}},
            ],
            "publication_year": 2025,
            "primary_location": {
                "source": {"display_name": "IEEE Access"},
                "pdf_url": "https://arxiv.org/pdf/2503.06938v1",
            },
            "cited_by_count": 19,
            "doi": "https://doi.org/10.48550/arXiv.2503.06938",
            "ids": {"openalex": "https://openalex.org/W4391234567"},
            "abstract_inverted_index": {"Strict": [0], "evaluation": [1], "protocol.": [2]},
        }
        norm = discover_papers.normalize_openalex_work(work)
        self.assertEqual(norm["openalex_id"], "W4391234567")
        self.assertEqual(norm["title"], "Subject-Disjoint Fall Detection Benchmark")
        self.assertEqual(norm["authors"], ["Jane Doe", "John Smith"])
        self.assertEqual(norm["year"], 2025)
        self.assertEqual(norm["venue"], "IEEE Access")
        self.assertEqual(norm["citationCount"], 19)
        self.assertEqual(norm["doi"], "10.48550/arXiv.2503.06938")
        self.assertEqual(norm["arxiv_id"], "2503.06938")
        self.assertEqual(norm["abstract"], "Strict evaluation protocol.")

    def test_openalex_cli_json_and_429_blocked(self):
        oa_payload = {
            "meta": {"count": 1},
            "results": [
                {
                    "id": "https://openalex.org/W111",
                    "display_name": "OpenAlex Graph Benchmark",
                    "authorships": [{"author": {"display_name": "Ada Lovelace"}}],
                    "publication_year": 2024,
                    "cited_by_count": 14,
                    "doi": "https://doi.org/10.1000/oa.1",
                    "abstract_inverted_index": {"Clean": [0], "benchmark.": [1]},
                }
            ],
        }
        buf = io.StringIO()
        with mock.patch.object(discover_papers, "_http_get", return_value=json.dumps(oa_payload)):
            with redirect_stdout(buf):
                rc = discover_papers.main(["openalex", "graph benchmark", "--year-min", "2023", "--sort", "citations", "--json"])
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertEqual(out["total"], 1)
        self.assertEqual(out["papers"][0]["openalex_id"], "W111")
        self.assertEqual(out["papers"][0]["doi"], "10.1000/oa.1")

        err_buf = io.StringIO()
        http_429 = urllib.error.HTTPError("https://api.openalex.org/works", 429, "Too Many Requests", {}, None)
        with mock.patch.object(discover_papers, "_http_get", side_effect=http_429):
            with redirect_stderr(err_buf):
                rc = discover_papers.main(["openalex", "graph benchmark"])
        self.assertEqual(rc, 1)
        self.assertIn("OpenAlex: blocked (rate limited HTTP 429)", err_buf.getvalue())

    def test_novelty_scoring_bands_and_cli_inferred_status(self):
        topic = "Benchmarking ST-GCN fall detection under subject-disjoint cross-dataset splits"

        unrelated = [
            {
                "title": "Quantum Error Correction in Superconducting Qubits",
                "abstract": "Surface codes mitigate decoherence in cryogenic hardware.",
                "year": 2025,
                "source": "openalex",
                "openalex_id": "W1",
            }
        ]
        res_go = discover_papers.assess_novelty(topic, unrelated)
        self.assertEqual(res_go["status"], "inferred")
        self.assertEqual(res_go["recommendation"], "go")
        self.assertGreater(res_go["novelty_score"], 0.55)

        moderate = [
            {
                "title": "Subject-Disjoint ST-GCN Fall Detection on Indoor Cameras",
                "abstract": "We evaluate ST-GCN fall detection under subject-disjoint splits on indoor video.",
                "year": 2024,
                "source": "openalex",
                "openalex_id": "W2",
            }
        ]
        res_diff = discover_papers.assess_novelty(topic, moderate)
        self.assertEqual(res_diff["recommendation"], "differentiate")

        near_dup = [
            {
                "title": "Benchmarking ST-GCN Fall Detection Under Subject-Disjoint Cross-Dataset Splits",
                "abstract": "We benchmark ST-GCN fall detection under subject-disjoint cross-dataset splits.",
                "year": 2025,
                "source": "openalex",
                "openalex_id": "W3",
            }
        ]
        res_high = discover_papers.assess_novelty(topic, near_dup)
        self.assertEqual(res_high["recommendation"], "high-overlap")
        self.assertLessEqual(res_high["novelty_score"], 0.25)

        oa_payload = {"meta": {"count": 1}, "results": [{"id": "W1", "display_name": unrelated[0]["title"]}]}
        buf = io.StringIO()
        with mock.patch.object(discover_papers, "_http_get", return_value=json.dumps(oa_payload)):
            with redirect_stdout(buf):
                rc = discover_papers.main(["novelty", topic, "--source", "openalex", "--json"])
        self.assertEqual(rc, 0)
        cli_out = json.loads(buf.getvalue())
        self.assertEqual(cli_out["status"], "inferred")
        self.assertEqual(cli_out["recommendation"], "go")

    def test_openalex_env_params_and_headers(self):
        captured = {}

        def fake_get(url, headers=None, timeout=20):
            captured["url"] = url
            captured["headers"] = headers or {}
            return json.dumps({"meta": {"count": 0}, "results": []})

        with mock.patch.dict(
            "os.environ",
            {"OPENALEX_EMAIL": "researcher@example.edu", "OPENALEX_API_KEY": "oa_test_key"},
            clear=False,
        ):
            with mock.patch.object(discover_papers, "_http_get", side_effect=fake_get):
                with redirect_stdout(io.StringIO()):
                    rc = discover_papers.main(["openalex", "skeleton graph", "--json"])
        self.assertEqual(rc, 0)
        self.assertIn("mailto=researcher%40example.edu", captured["url"])
        self.assertIn("api_key=oa_test_key", captured["url"])
        self.assertIn("mailto:researcher@example.edu", captured["headers"].get("User-Agent", ""))

    def test_novelty_both_sources_partial_and_total_block(self):
        http_429 = urllib.error.HTTPError("https://export.arxiv.org", 429, "Too Many Requests", {}, None)

        def oa_ok_arxiv_429(url, headers=None, timeout=20):
            if "openalex.org" in url:
                return json.dumps({"meta": {"count": 1}, "results": [{"id": "W9", "display_name": "Unrelated Biology Paper"}]})
            raise http_429

        out_buf, err_buf = io.StringIO(), io.StringIO()
        with mock.patch.object(discover_papers, "_http_get", side_effect=oa_ok_arxiv_429):
            with redirect_stdout(out_buf), redirect_stderr(err_buf):
                rc = discover_papers.main(["novelty", "ST-GCN fall detection", "--source", "both", "--json"])
        self.assertEqual(rc, 0)
        parsed = json.loads(out_buf.getvalue())
        self.assertEqual(parsed["blocked_sources"], ["arxiv"])

        with mock.patch.object(discover_papers, "_http_get", side_effect=http_429):
            with redirect_stderr(io.StringIO()):
                rc_all_blocked = discover_papers.main(["novelty", "ST-GCN fall detection", "--source", "both"])
        self.assertEqual(rc_all_blocked, 1)

    def test_normalize_openalex_work_non_dict_and_string_abstract_fallback(self):
        self.assertEqual(discover_papers.normalize_openalex_work(None), {})
        norm = discover_papers.normalize_openalex_work(
            {"id": "W77", "title": "Fallback Title", "abstract": "Plain   string   abstract."}
        )
        self.assertEqual(norm["openalex_id"], "W77")
        self.assertEqual(norm["abstract"], "Plain string abstract.")

    def test_novelty_zero_candidates_returns_inconclusive_and_sentence_arxiv_filter(self):
        empty_res = discover_papers.assess_novelty("Some completely unreturned query", [])
        self.assertEqual(empty_res["recommendation"], "inconclusive")
        self.assertIsNone(empty_res["novelty_score"])

        captured_urls = []

        def fake_arxiv_get(url, headers=None, timeout=20):
            captured_urls.append(url)
            return SAMPLE_ARXIV_ATOM

        with mock.patch.object(discover_papers, "_http_get", side_effect=fake_arxiv_get):
            with redirect_stdout(io.StringIO()):
                rc = discover_papers.main(
                    ["novelty", "We propose benchmarking graph models, under subject-disjoint splits!", "--source", "arxiv"]
                )
        self.assertEqual(rc, 0)
        self.assertNotIn("propose", captured_urls[0].lower())
        self.assertIn("benchmarking", captured_urls[0].lower())


if __name__ == "__main__":
    unittest.main()
