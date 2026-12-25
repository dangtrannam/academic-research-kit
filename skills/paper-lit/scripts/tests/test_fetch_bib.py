import sys
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
