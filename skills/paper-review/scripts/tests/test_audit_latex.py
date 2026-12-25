import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import audit_latex  # noqa: E402


class TestAuditLatex(unittest.TestCase):
    def test_ieee_bibitem_and_missing_unused_detection(self):
        tex = "\n".join(
            [
                r"\documentclass[conference]{IEEEtran}",
                r"\usepackage{cite}",
                r"\begin{document}",
                r"\section{Introduction}",
                r"Prior work \cite{b1} and missing \cite{missing_key}.",
                r"\begin{thebibliography}{00}",
                r"\bibitem{b1} A. Author, Title, 2024.",
                r"\bibitem{unused_b2} B. Author, Unused, 2025.",
                r"\end{thebibliography}",
                r"\end{document}",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "main.tex"
            p.write_text(tex, encoding="utf-8")
            report = audit_latex.run_audit("citations", [str(p)], venue="ieee")
            msgs = [f["message"] for f in report["flags"]]
            self.assertTrue(any("Undefined citation 'missing_key'" in m for m in msgs))
            self.assertTrue(any("Unused bibliography entry 'unused_b2'" in m for m in msgs))
            self.assertTrue(any("Manual \\bibitem block" in m for m in msgs))
            self.assertFalse(any("Bare \\cite{}" in m for m in msgs))

    def test_ieee_with_bib_file(self):
        tex = "\n".join(
            [
                r"\documentclass[conference]{IEEEtran}",
                r"\usepackage{cite}",
                r"\begin{document}",
                r"See \cite{Keskes2021}.",
                r"\bibliographystyle{IEEEtran}",
                r"\bibliography{refs}",
                r"\end{document}",
            ]
        )
        bib = "@article{Keskes2021,\n  author={O. Keskes},\n  title={ST-GCN},\n  year={2021}\n}\n"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "refs.bib").write_text(bib, encoding="utf-8")
            tex_p = root / "paper.tex"
            tex_p.write_text(tex, encoding="utf-8")
            report = audit_latex.run_audit("citations", [str(tex_p)], venue="ieee")
            self.assertEqual(report["flags"], [])

    def test_thesis_mode_flags_numbered_and_bare_cite(self):
        tex = r"\section{Intro}" + "\n" + r"Shown in [1] and \cite{foo}." + "\n"
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "ch1.tex"
            p.write_text(tex, encoding="utf-8")
            report = audit_latex.run_audit("citations", [str(p)], venue="thesis", bib_override=[])
            msgs = [f["message"] for f in report["flags"]]
            self.assertTrue(any("Numbered citation '[1]'" in m for m in msgs))
            self.assertTrue(any("Bare \\cite{}" in m for m in msgs))

    def test_latex_syntax_catches_real_bugs_and_skips_safe_underscores(self):
        tex = "\n".join(
            [
                r"\begin{document}",
                r"\section{Method}\label{sec:my_method}",
                r"See \ref{sec:my_method} and \ref{sec:missing_ref}.",
                r"\includegraphics{my_fig_v2.png}",
                r"Velocity $v_{vertical}$ is computed.",
                r"Unescaped prose_name here.",
                r"\label{dup_lbl}\label{dup_lbl}",
                r"\begin{figure}",
                r"Draft TODO item",
                r"\end{document}",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "draft.tex"
            p.write_text(tex, encoding="utf-8")
            report = audit_latex.run_audit("latex-syntax", [str(p)], venue="ieee")
            msgs = [f["message"] for f in report["flags"]]
            self.assertTrue(any("Undefined reference 'sec:missing_ref'" in m for m in msgs))
            self.assertTrue(any("Duplicate \\label{dup_lbl}" in m for m in msgs))
            self.assertTrue(any("Unescaped" in m or "unescaped '_'" in m for m in msgs))
            self.assertTrue(any("Unresolved placeholder marker 'TODO'" in m for m in msgs))
            self.assertTrue(any("Mismatched \\end{document}" in m or "Unclosed" in m for m in msgs))
            # Safe underscores must not appear as unescaped warnings
            flagged_snippets = [f["snippet"] for f in report["flags"] if "unescaped '_'" in f["message"]]
            self.assertEqual(len(flagged_snippets), 1)
            self.assertIn("prose_name", flagged_snippets[0])

    def test_logs_parses_bibtex_and_latex_warnings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tex_p = root / "paper.tex"
            tex_p.write_text(r"\section{A}", encoding="utf-8")
            (root / "paper.blg").write_text("Warning--empty year in Smith2024\n", encoding="utf-8")
            (root / "paper.log").write_text(
                "LaTeX Warning: Citation `MissingKey' on page 2 undefined on input line 42.\n",
                encoding="utf-8",
            )
            report = audit_latex.run_audit("logs", [str(tex_p)], venue="ieee")
            msgs = [f["message"] for f in report["flags"]]
            self.assertTrue(any("bibtex: Warning--empty year in Smith2024" in m for m in msgs))
            self.assertTrue(any("Citation `MissingKey'" in m for m in msgs))

    def test_latex_syntax_catches_unescaped_percent_after_digit_and_ot1_angle_brackets(self):
        tex = "\n".join(
            [
                r"\begin{document}",
                r"Score dropped (81.06%) and commented out prose.",
                r"Properly escaped 81.06\% stays valid.",
                r"% 50% comment line stays valid",
                r"Dataset duration (>66 h) in text mode.",
                r"Math mode ($>$66 h) stays valid.",
                r"\begin{tabularx}{\columnwidth}{>{\raggedright\arraybackslash}X r}",
                r"a & b \\",
                r"\end{tabularx}",
                r"\end{document}",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "enc.tex"
            p.write_text(tex, encoding="utf-8")
            report = audit_latex.run_audit("latex-syntax", [str(p)], venue="ieee")
            pct_flags = [f for f in report["flags"] if "unescaped '%'" in f["message"]]
            ang_flags = [f for f in report["flags"] if "OT1 encoding" in f["message"]]
            self.assertEqual(len(pct_flags), 1)
            self.assertEqual(pct_flags[0]["line"], 2)
            self.assertEqual(pct_flags[0]["severity"], "error")
            self.assertEqual(len(ang_flags), 1)
            self.assertEqual(ang_flags[0]["line"], 5)

            p_t1 = Path(tmp) / "enc_t1.tex"
            p_t1.write_text("\\usepackage[T1]{fontenc}\n" + tex, encoding="utf-8")
            report_t1 = audit_latex.run_audit("latex-syntax", [str(p_t1)], venue="ieee")
            self.assertFalse(any("OT1 encoding" in f["message"] for f in report_t1["flags"]))

    def test_ieee_skips_bstctl_entry(self):
        tex = "\n".join(
            [
                r"\documentclass[conference]{IEEEtran}",
                r"\begin{document}",
                r"\bstctlcite{IEEEexample:BSTcontrol}",
                r"See \cite{Ref1}.",
                r"\bibliographystyle{IEEEtran}",
                r"\bibliography{refs}",
                r"\end{document}",
            ]
        )
        bib = "\n".join(
            [
                "@IEEEtranBSTCTL{IEEEexample:BSTcontrol,",
                "  CTLdash_repeated_names = {no}",
                "}",
                "@article{Ref1,",
                "  author={A. One},",
                "  title={Title},",
                "  year={2025}",
                "}",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "refs.bib").write_text(bib, encoding="utf-8")
            tex_p = root / "paper.tex"
            tex_p.write_text(tex, encoding="utf-8")
            report = audit_latex.run_audit("citations", [str(tex_p)], venue="ieee")
            self.assertEqual(report["flags"], [])

    def test_logs_flags_severe_overfull_and_page_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tex_p = root / "paper.tex"
            tex_p.write_text(r"\section{A}", encoding="utf-8")
            log_text = "\n".join(
                [
                    "Overfull \\hbox (3.86pt too wide) in paragraph at lines 10--12",
                    "Overfull \\hbox (116.13pt too wide) in paragraph at lines 88--105",
                    "Output written on main.pdf (9 pages, 443437 bytes).",
                ]
            )
            (root / "paper.log").write_text(log_text, encoding="utf-8")
            report = audit_latex.run_audit("logs", [str(tex_p)], venue="ieee", max_pages=8)
            msgs = [f["message"] for f in report["flags"]]
            self.assertTrue(any("116.13pt" in m for m in msgs))
            self.assertFalse(any("3.86pt" in m for m in msgs))
            self.assertTrue(any("9 pages" in m and "8" in m for m in msgs))

            report_ok = audit_latex.run_audit("logs", [str(tex_p)], venue="ieee", max_pages=9)
            self.assertFalse(any("pages" in f["message"] for f in report_ok["flags"]))

    def test_find_logs_ignores_stale_redirect_logs_when_tex_is_given(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tex_p = root / "main.tex"
            tex_p.write_text(r"\section{Clean}", encoding="utf-8")
            (root / "main.log").write_text("Output written on main.pdf (8 pages, 1000 bytes).\n", encoding="utf-8")
            (root / "build1.log").write_text(
                "LaTeX Warning: Citation `StalePass1' on page 1 undefined on input line 9.\n",
                encoding="utf-8",
            )
            report_file = audit_latex.run_audit("logs", [str(tex_p)], venue="ieee", max_pages=8)
            self.assertEqual(report_file["flags"], [])

            report_dir = audit_latex.run_audit("logs", [str(root)], venue="ieee", max_pages=8)
            self.assertEqual(report_dir["flags"], [])

    def test_overlap_check_and_fail_on_error_exit_codes(self):
        prior_tex = "\n".join(
            [
                r"\documentclass[conference]{IEEEtran}",
                r"\author{Shared Author Name and Shared University Affiliation Department}",
                r"\begin{document}",
                r"\maketitle",
                r"Our six biomechanical threshold rules inspect twenty consecutive skeleton frames.",
                r"\end{document}",
            ]
        )
        clean_followup = "\n".join(
            [
                r"\documentclass[conference]{IEEEtran}",
                r"\author{Shared Author Name and Shared University Affiliation Department}",
                r"\begin{document}",
                r"\maketitle",
                r"We evaluate a connected geodesic graph classifier across three unseen datasets.",
                r"\end{document}",
            ]
        )
        copied_followup = "\n".join(
            [
                r"\documentclass[conference]{IEEEtran}",
                r"\begin{document}",
                r"\maketitle",
                r"As before, our six biomechanical threshold rules inspect twenty consecutive frames.",
                r"\end{document}",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p1 = root / "paper1.tex"
            p2_ok = root / "paper2_ok.tex"
            p2_bad = root / "paper2_bad.tex"
            p1.write_text(prior_tex, encoding="utf-8")
            p2_ok.write_text(clean_followup, encoding="utf-8")
            p2_bad.write_text(copied_followup, encoding="utf-8")

            with contextlib.redirect_stdout(io.StringIO()):
                ok_code = audit_latex.main(
                    ["overlap", str(p2_ok), "--against", str(p1), "--ngram", "7", "--fail-on-error", "--json"]
                )
                report_only_code = audit_latex.main(
                    ["overlap", str(p2_bad), "--against", str(p1), "--ngram", "7", "--json"]
                )
                fail_code = audit_latex.main(
                    ["overlap", str(p2_bad), "--against", str(p1), "--ngram", "7", "--fail-on-error", "--json"]
                )
            self.assertEqual(ok_code, 0)
            self.assertEqual(report_only_code, 0)
            self.assertEqual(fail_code, 1)


if __name__ == "__main__":
    unittest.main()
