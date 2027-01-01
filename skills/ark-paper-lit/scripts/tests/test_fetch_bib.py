import io
import json
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fetch_bib  # noqa: E402


SAMPLE_ATOM = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:arxiv="http://arxiv.org/schemas/atom"
      xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
  <opensearch:totalResults>2</opensearch:totalResults>
  <entry>
    <id>http://arxiv.org/abs/2503.06938v1</id>
    <published>2025-03-10T00:00:00Z</published>
    <updated>2025-03-11T00:00:00Z</updated>
    <title>Modeling Human Skeleton Joint Dynamics for Fall Detection</title>
    <summary>We model joint kinematics for reliable fall detection.</summary>
    <author><name>Jane Zahan</name></author>
    <author><name>Ali Hassan</name></author>
    <arxiv:primary_category term="cs.CV"/>
    <category term="cs.CV"/>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2401.00001v2</id>
    <published>2024-01-01T00:00:00Z</published>
    <updated>2024-02-01T00:00:00Z</updated>
    <title>Old Retracted Study</title>
    <summary>This submission has been withdrawn by the authors.</summary>
    <author><name>Bob Example</name></author>
    <category term="cs.LG"/>
  </entry>
</feed>
"""


class TestFetchBib(unittest.TestCase):
    def test_parse_arxiv_atom_and_withdrawn_flag(self):
        parsed = fetch_bib.parse_arxiv_atom(SAMPLE_ATOM)
        self.assertEqual(parsed["total_results"], 2)
        self.assertEqual(len(parsed["entries"]), 2)
        first, second = parsed["entries"]
        self.assertEqual(first["id"], "2503.06938")
        self.assertEqual(first["versioned_id"], "2503.06938v1")
        self.assertEqual(first["authors"], ["Jane Zahan", "Ali Hassan"])
        self.assertFalse(first["withdrawn"])
        self.assertTrue(second["withdrawn"])

    def test_entry_to_bibtex_preserves_versioned_id(self):
        entry = fetch_bib.parse_arxiv_atom(SAMPLE_ATOM)["entries"][0]
        bib = fetch_bib.entry_to_bibtex(entry)
        self.assertIn("@article{Zahan2025_250306938v1,", bib)
        self.assertIn("journal       = {arXiv preprint arXiv:2503.06938v1},", bib)
        self.assertIn("eprint        = {2503.06938v1},", bib)
        self.assertIn("author        = {Jane Zahan and Ali Hassan},", bib)

        published_entry = dict(entry, journal_ref="IEEE DICTA 2021, pp. 1-7")
        bib_pub = fetch_bib.entry_to_bibtex(published_entry)
        self.assertIn("journal       = {IEEE DICTA 2021, pp. 1-7},", bib_pub)

    def test_crossref_to_bibtex(self):
        msg = {
            "DOI": "10.1109/ACCESS.2021.3058219",
            "type": "journal-article",
            "title": ["Vision-Based Fall Detection Using ST-GCN"],
            "author": [{"given": "Oussama", "family": "Keskes"}, {"given": "Rita", "family": "Noumeir"}],
            "published-print": {"date-parts": [[2021, 7]]},
            "container-title": ["IEEE Access"],
            "volume": "9",
            "page": "100-110",
        }
        bib = fetch_bib.crossref_to_bibtex(msg)
        self.assertIn("@article{Keskes2021_", bib)
        self.assertIn("journal   = {IEEE Access},", bib)
        self.assertIn("doi       = {10.1109/ACCESS.2021.3058219},", bib)

    def test_build_arxiv_search_query_tokens_phrases_and_raw(self):
        q1 = fetch_bib.build_arxiv_search_query('fall detection "ST-GCN"')
        self.assertEqual(q1, 'all:fall AND all:detection AND all:ST-GCN')
        q2 = fetch_bib.build_arxiv_search_query('"fall detection" ST-GCN', category="cs.CV")
        self.assertEqual(q2, 'all:"fall detection" AND all:ST-GCN AND cat:cs.CV')
        q3 = fetch_bib.build_arxiv_search_query(
            raw_query='all:"fall detection" AND (all:"ST-GCN" OR all:"cross-dataset")',
            author="Jane Doe",
        )
        self.assertEqual(
            q3,
            '(all:"fall detection" AND (all:"ST-GCN" OR all:"cross-dataset")) AND au:"Jane Doe"',
        )
        with self.assertRaises(ValueError):
            fetch_bib.build_arxiv_search_query(query="fall", raw_query="all:fall")
        with self.assertRaises(ValueError):
            fetch_bib.build_arxiv_search_query()

    def test_parse_arxiv_atom_comment_withdrawal_and_journal_ref(self):
        atom = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:arxiv="http://arxiv.org/schemas/atom"
      xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
  <opensearch:totalResults>2</opensearch:totalResults>
  <entry>
    <id>http://arxiv.org/abs/2503.00001v2</id>
    <published>2025-03-01T00:00:00Z</published>
    <updated>2025-04-01T00:00:00Z</updated>
    <title>Sample Comment Withdrawal</title>
    <summary>Normal abstract text with no withdrawal notice.</summary>
    <arxiv:comment>Withdrawn due to misleading results in Table 2.</arxiv:comment>
    <author><name>Alice Test</name></author>
    <category term="cs.CV"/>
  </entry>
  <entry>
    <id>http://arxiv.org/abs/2503.00002v1</id>
    <published>2025-03-02T00:00:00Z</published>
    <updated>2025-03-02T00:00:00Z</updated>
    <title>Published Elsewhere</title>
    <summary>Discusses misleading results in prior benchmarks.</summary>
    <arxiv:comment>12 pages, accepted.</arxiv:comment>
    <arxiv:journal_ref>IEEE DICTA 2021, pp. 1-8</arxiv:journal_ref>
    <author><name>Bob Test</name></author>
    <category term="cs.CV"/>
  </entry>
</feed>
"""
        parsed = fetch_bib.parse_arxiv_atom(atom)
        first, second = parsed["entries"]
        self.assertTrue(first["withdrawn"])
        self.assertIn("misleading results", first["comment"])
        self.assertFalse(second["withdrawn"])
        self.assertEqual(second["journal_ref"], "IEEE DICTA 2021, pp. 1-8")

    def test_extract_crossref_alerts_detects_updates_and_retracted_title(self):
        clean = {"title": ["Normal Paper"], "update-to": []}
        self.assertEqual(fetch_bib.extract_crossref_alerts(clean), [])

        updated = {
            "title": ["RETRACTED: Bad Study"],
            "update-to": [{"type": "retraction", "DOI": "10.1000/ret.1"}],
        }
        alerts = fetch_bib.extract_crossref_alerts(updated)
        self.assertEqual(len(alerts), 2)
        self.assertTrue(any("retraction" in a and "10.1000/ret.1" in a for a in alerts))
        self.assertTrue(any("title" in a.lower() for a in alerts))

    def test_validate_bib_text_valid_and_skip_meta(self):
        bib = """
        @string{ieee = "IEEE Access"}
        @article{Keskes2021,
          author = {Keskes, Oussama and Noumeir, Rita},
          title = {{Vision-Based Fall Detection Using ST-GCN}},
          journal = ieee,
          year = {2021},
        }
        """
        res = fetch_bib.validate_bib_text(bib)
        self.assertEqual(res["entry_count"], 1)
        self.assertEqual(res["errors"], [])
        self.assertEqual(res["warnings"], [])

    def test_validate_bib_text_catches_duplicates_placeholders_missing_and_unbalanced(self):
        bib_dup_placeholder = """
        @article{dupKey,
          author = {A},
          title = {T1},
          year = {2024}
        }
        @article{dupKey,
          author = {B},
          title = {T2},
          year = {2025}
        }
        @article{PLACEHOLDER_smith2025_verify,
          author = {Smith}
        }
        """
        res = fetch_bib.validate_bib_text(bib_dup_placeholder)
        msgs = [e["message"] for e in res["errors"]]
        self.assertTrue(any("Duplicate citation key 'dupKey'" in m for m in msgs))
        self.assertTrue(any("Unresolved placeholder" in m for m in msgs))
        warn_msgs = [w["message"] for w in res["warnings"]]
        self.assertTrue(any("missing 'title'" in m for m in warn_msgs))
        self.assertTrue(any("missing 'year'" in m for m in warn_msgs))

        bad_brace = "@article{broken,\n  title = {Unclosed\n"
        res2 = fetch_bib.validate_bib_text(bad_brace)
        self.assertTrue(any("Unbalanced" in e["message"] for e in res2["errors"]))

    def test_validate_bib_warns_on_missing_journal_or_booktitle(self):
        bib = """
        @article{NoJournal2025,
          author = {Alice Doe},
          title = {Preprint Without Journal},
          year = {2025}
        }
        @inproceedings{NoBooktitle2026,
          author = {Bob Roe},
          title = {Conference Entry Without Booktitle},
          year = {2026}
        }
        """
        res = fetch_bib.validate_bib_text(bib)
        self.assertEqual(res["errors"], [])
        warn_msgs = [w["message"] for w in res["warnings"]]
        self.assertTrue(any("missing 'journal'" in m for m in warn_msgs))
        self.assertTrue(any("missing 'booktitle'" in m for m in warn_msgs))

    def test_title_similarity_handles_latex_braces_and_punctuation(self):
        sim = fetch_bib.title_similarity(
            r"{Vision-Based} Fall Detection Using \textbf{ST-GCN}: A Study",
            "Vision-based fall detection using ST-GCN - a study",
        )
        self.assertGreaterEqual(sim, 0.98)
        self.assertLess(
            fetch_bib.title_similarity("Quantum Error Correction", "Vision-Based Fall Detection"),
            0.35,
        )

    def test_verify_bib_layer1_arxiv_verified_and_withdrawn_suspicious(self):
        bib = """
        @IEEEtranBSTCTL{IEEEexample:BSTcontrol,
          CTLdash_repeated_names = {no}
        }
        @article{Zahan2025,
          author = {Jane Zahan and Ali Hassan},
          title = {{Modeling Human Skeleton Joint Dynamics for Fall Detection}},
          journal = {arXiv preprint arXiv:2503.06938v1},
          eprint = {2503.06938v1},
          year = {2025}
        }
        @article{Bob2024,
          author = {Bob Example},
          title = {Old Retracted Study},
          eprint = {2401.00001v2},
          year = {2024}
        }
        """

        def fake_get(url, headers=None, timeout=20):
            if "2503.06938v1" in url:
                return SAMPLE_ATOM
            if "2401.00001v2" in url:
                only_second = SAMPLE_ATOM.split(b"<entry>")[0] + b"<entry>" + SAMPLE_ATOM.split(b"<entry>")[2]
                return only_second
            raise AssertionError(f"Unexpected URL {url}")

        with mock.patch.object(fetch_bib, "_http_get", side_effect=fake_get):
            report = fetch_bib.verify_bib_text(bib, delay=0.0)
        self.assertEqual(report["skipped"], 1)
        self.assertEqual(report["verified"], 1)
        self.assertEqual(report["suspicious"], 1)
        self.assertEqual(report["hallucinated"], 0)
        self.assertAlmostEqual(report["integrity_score"], 0.5, places=3)
        by_key = {e["key"]: e for e in report["entries"]}
        self.assertEqual(by_key["Zahan2025"]["status"], "VERIFIED")
        self.assertEqual(by_key["Zahan2025"]["method"], "arxiv_id")
        self.assertEqual(by_key["Bob2024"]["status"], "SUSPICIOUS")
        self.assertTrue(any("withdrawn" in a.lower() for a in by_key["Bob2024"]["alerts"]))

    def test_verify_bib_layer2_crossref_verified_and_retraction_alert(self):
        bib = """
        @article{Keskes2021,
          author = {Oussama Keskes and Rita Noumeir},
          title = {{Vision-Based Fall Detection Using ST-GCN}},
          journal = {IEEE Access},
          year = {2021},
          doi = {10.1109/ACCESS.2021.3058219}
        }
        @article{Retracted2022,
          author = {Bad Author},
          title = {Bad Study on Sensors},
          journal = {Sensors},
          year = {2022},
          doi = {10.1000/ret.2022}
        }
        """

        def fake_get(url, headers=None, timeout=20):
            if "3058219" in url:
                return json.dumps(
                    {
                        "message": {
                            "title": ["Vision-Based Fall Detection Using ST-GCN"],
                            "published-print": {"date-parts": [[2021, 7]]},
                            "update-to": [],
                        }
                    }
                ).encode("utf-8")
            if "ret.2022" in url:
                return json.dumps(
                    {
                        "message": {
                            "title": ["Bad Study on Sensors"],
                            "published-print": {"date-parts": [[2022, 1]]},
                            "update-to": [{"type": "retraction", "DOI": "10.1000/notice"}],
                        }
                    }
                ).encode("utf-8")
            raise AssertionError(f"Unexpected URL {url}")

        with mock.patch.object(fetch_bib, "_http_get", side_effect=fake_get):
            report = fetch_bib.verify_bib_text(bib, delay=0.0)
        by_key = {e["key"]: e for e in report["entries"]}
        self.assertEqual(by_key["Keskes2021"]["status"], "VERIFIED")
        self.assertEqual(by_key["Keskes2021"]["method"], "doi")
        self.assertEqual(by_key["Retracted2022"]["status"], "SUSPICIOUS")
        self.assertTrue(any("retraction" in a.lower() for a in by_key["Retracted2022"]["alerts"]))

    def test_verify_bib_layer3_openalex_and_blocked_vs_hallucinated_cli(self):
        bib = """
        @inproceedings{RealConf2023,
          author = {Ada Lovelace},
          title = {Spatial Temporal Graph Convolutions for Skeleton Action Recognition},
          booktitle = {AAAI},
          year = {2023}
        }
        @inproceedings{PartialMatch2023,
          author = {Ada Lovelace},
          title = {Spatial Temporal Graph Convolutions for Cooking},
          booktitle = {AAAI},
          year = {2023}
        }
        @article{Fabricated2025,
          author = {Ghost Writer},
          title = {Nonexistent Hyperbolic Quantum Telepathy Benchmark},
          journal = {Fake Letters},
          year = {2025}
        }
        """

        def fake_oa(url, headers=None, timeout=20):
            if "Skeleton" in url:
                res = [{"display_name": "Spatial Temporal Graph Convolutions for Skeleton Action Recognition", "publication_year": 2023}]
            elif "Cooking" in url:
                res = [{"display_name": "Spatial Temporal Graph Convolutions for Action Recognition", "publication_year": 2023}]
            else:
                res = [{"display_name": "Unrelated Astronomy Survey", "publication_year": 2020}]
            return json.dumps({"results": res}).encode("utf-8")

        with tempfile.TemporaryDirectory() as tmp:
            bib_p = Path(tmp) / "refs.bib"
            bib_p.write_text(bib, encoding="utf-8")

            buf = io.StringIO()
            with mock.patch.object(fetch_bib, "_http_get", side_effect=fake_oa):
                with redirect_stdout(buf):
                    rc = fetch_bib.main(["verify-bib", str(bib_p), "--delay", "0", "--fail-on-hallucinated", "--json"])
            self.assertEqual(rc, 1)
            out = json.loads(buf.getvalue())
            by_key = {e["key"]: e for e in out["entries"]}
            self.assertEqual(by_key["RealConf2023"]["status"], "VERIFIED")
            self.assertEqual(by_key["PartialMatch2023"]["status"], "SUSPICIOUS")
            self.assertEqual(by_key["Fabricated2025"]["status"], "HALLUCINATED")

            # HTTP 429 / offline must classify as BLOCKED (exit 0 even with --fail-on-hallucinated)
            http_429 = urllib.error.HTTPError("https://api.openalex.org/works", 429, "Too Many Requests", {}, None)
            buf_blk = io.StringIO()
            with mock.patch.object(fetch_bib, "_http_get", side_effect=http_429):
                with redirect_stdout(buf_blk):
                    rc_blk = fetch_bib.main(["verify-bib", str(bib_p), "--delay", "0", "--fail-on-hallucinated", "--json"])
            self.assertEqual(rc_blk, 0)
            out_blk = json.loads(buf_blk.getvalue())
            self.assertEqual(out_blk["blocked"], 3)
            self.assertEqual(out_blk["hallucinated"], 0)
            self.assertIsNone(out_blk["integrity_score"])

    def test_verify_bib_year_mismatch_downgrades_to_suspicious(self):
        bib = """
        @article{WrongYear2019,
          author = {Oussama Keskes},
          title = {Vision-Based Fall Detection Using ST-GCN},
          journal = {IEEE Access},
          year = {2018},
          doi = {10.1109/ACCESS.2021.3058219}
        }
        """
        payload = json.dumps(
            {
                "message": {
                    "title": ["Vision-Based Fall Detection Using ST-GCN"],
                    "published-print": {"date-parts": [[2021, 7]]},
                    "update-to": [],
                }
            }
        ).encode("utf-8")
        with mock.patch.object(fetch_bib, "_http_get", return_value=payload):
            rep = fetch_bib.verify_bib_text(bib, delay=0.0)
        self.assertEqual(rep["entries"][0]["status"], "SUSPICIOUS")
        self.assertTrue(any("Year mismatch" in a for a in rep["entries"][0]["alerts"]))

    def test_verify_bib_404_doi_falls_back_to_openalex_with_mismatch_alert(self):
        bib = """
        @article{BadDoi2023,
          author = {Ada Lovelace},
          title = {Spatial Temporal Graph Convolutions for Skeleton Action Recognition},
          journal = {IEEE Access},
          year = {2023},
          doi = {10.1109/FAKE.999999}
        }
        """
        http_404 = urllib.error.HTTPError("https://api.crossref.org", 404, "Not Found", {}, None)

        def fake_get(url, headers=None, timeout=20):
            if "crossref.org" in url:
                raise http_404
            return json.dumps(
                {
                    "results": [
                        {
                            "display_name": "Spatial Temporal Graph Convolutions for Skeleton Action Recognition",
                            "publication_year": 2023,
                        }
                    ]
                }
            ).encode("utf-8")

        with mock.patch.object(fetch_bib, "_http_get", side_effect=fake_get):
            rep = fetch_bib.verify_bib_text(bib, delay=0.0)
        # Title matched on OpenAlex, but declared DOI 404'd -> SUSPICIOUS rather than clean VERIFIED
        self.assertEqual(rep["entries"][0]["status"], "SUSPICIOUS")
        self.assertTrue(any("404" in a for a in rep["entries"][0]["alerts"]))

    def test_verify_bib_unbalanced_and_empty_metadata_entries(self):
        rep_unbal = fetch_bib.verify_bib_text("@article{broken,\n  title = {Unclosed\n", delay=0.0)
        self.assertEqual(rep_unbal["entries"][0]["status"], "SUSPICIOUS")
        self.assertEqual(rep_unbal["entries"][0]["method"], "syntax_error")

        rep_empty = fetch_bib.verify_bib_text("@misc{EmptyKey,\n  author = {Nobody}\n}", delay=0.0)
        self.assertEqual(rep_empty["entries"][0]["status"], "HALLUCINATED")
        self.assertEqual(rep_empty["entries"][0]["method"], "none")

    def test_verify_bib_datacite_404_plus_openalex_429_is_blocked_not_hallucinated(self):
        bib = """
        @misc{ZenodoDataset2024,
          author = {Data Author},
          title = {Benchmark Skeleton Dataset Archive},
          year = {2024},
          doi = {10.5281/zenodo.1234567}
        }
        """
        cr_404 = urllib.error.HTTPError("https://api.crossref.org", 404, "Not Found", {}, None)
        oa_429 = urllib.error.HTTPError("https://api.openalex.org", 429, "Too Many Requests", {}, None)

        def fake_get(url, headers=None, timeout=20):
            if "crossref.org" in url:
                raise cr_404
            raise oa_429

        with mock.patch.object(fetch_bib, "_http_get", side_effect=fake_get):
            rep = fetch_bib.verify_bib_text(bib, delay=0.0)
        self.assertEqual(rep["entries"][0]["status"], "BLOCKED")
        self.assertEqual(rep["hallucinated"], 0)
        self.assertEqual(rep["blocked"], 1)

    def test_verify_bib_check_published_surfaces_peer_reviewed_doi(self):
        bib = """
        @article{Zahan2025_250306938v1,
          author = {Jane Zahan},
          title = {Modeling Human Skeleton Joint Dynamics for Fall Detection},
          journal = {arXiv preprint arXiv:2503.06938v1},
          year = {2025},
          eprint = {2503.06938v1}
        }
        """
        calls = []

        def fake_get(url, headers=None, timeout=20):
            calls.append(url)
            if "arxiv.org" in url:
                return SAMPLE_ATOM
            return json.dumps(
                {
                    "results": [
                        {
                            "display_name": "Modeling Human Skeleton Joint Dynamics for Fall Detection",
                            "doi": "https://doi.org/10.48550/arxiv.2503.06938",
                            "primary_location": {"source": {"display_name": "arXiv"}},
                        },
                        {
                            "display_name": "Modeling Human Skeleton Joint Dynamics for Fall Detection",
                            "doi": "https://doi.org/10.1007/978-3-032-37023-5_7",
                            "primary_location": {"source": {"display_name": "Computer Vision - ECCV 2026"}},
                        },
                    ]
                }
            ).encode("utf-8")

        with mock.patch.object(fetch_bib, "_http_get", side_effect=fake_get):
            rep_off = fetch_bib.verify_bib_text(bib, delay=0.0, check_published=False)
            self.assertEqual(len(calls), 1)
            self.assertEqual(rep_off["entries"][0]["status"], "VERIFIED")
            self.assertNotIn("published_doi", rep_off["entries"][0])

            calls.clear()
            rep_on = fetch_bib.verify_bib_text(bib, delay=0.0, check_published=True)
            self.assertEqual(len(calls), 2)
            rec = rep_on["entries"][0]
            self.assertEqual(rec["status"], "VERIFIED")
            self.assertEqual(rec["published_doi"], "10.1007/978-3-032-37023-5_7")
            self.assertTrue(any("Published DOI available: 10.1007/978-3-032-37023-5_7" in a for a in rec["alerts"]))


if __name__ == "__main__":
    unittest.main()
