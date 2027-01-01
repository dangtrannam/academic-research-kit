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

    def test_hygiene_catches_reasoning_tags_and_boilerplate_without_inline_false_positives(self):
        dirty_tex = "\n".join(
            [
                r"\begin{document}",
                r"<think>Let me draft the method</think>",
                r"[thinking] outline step",
                r"[tool] invoked",
                r"This section will describe our architecture and [INSERT TABLE HERE].",
                r"Lorem ipsum dolor sit amet.",
                r"\end{document}",
            ]
        )
        clean_tex = "\n".join(
            [
                r"\begin{document}",
                r"Our agent architecture invokes a [tool] module and a [plan] router inline.",
                r"We evaluate spatial-temporal graph convolutions across three benchmarks.",
                r"\end{document}",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p_dirty = root / "dirty.tex"
            p_clean = root / "clean.tex"
            p_dirty.write_text(dirty_tex, encoding="utf-8")
            p_clean.write_text(clean_tex, encoding="utf-8")

            rep_dirty = audit_latex.run_audit("hygiene", [str(p_dirty)], venue="ieee")
            self.assertGreaterEqual(len(rep_dirty["flags"]), 5)
            self.assertTrue(all(f["severity"] == "error" for f in rep_dirty["flags"]))

            rep_clean = audit_latex.run_audit("hygiene", [str(p_clean)], venue="ieee")
            self.assertEqual(rep_clean["flags"], [])

    def test_assets_resolves_explicit_omitted_ext_graphicspath_and_flags_missing(self):
        tex = "\n".join(
            [
                r"\documentclass[conference]{IEEEtran}",
                r"\graphicspath{{figs/}{plots/}}",
                r"\begin{document}",
                r"\includegraphics[width=\columnwidth]{direct.png}",
                r"\includegraphics{arch_diagram}",
                r"\includegraphics{missing_plot.pdf}",
                r"\end{document}",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "figs").mkdir()
            (root / "direct.png").write_bytes(b"PNG")
            (root / "figs" / "arch_diagram.pdf").write_bytes(b"%PDF")
            tex_p = root / "main.tex"
            tex_p.write_text(tex, encoding="utf-8")

            rep = audit_latex.run_audit("assets", [str(tex_p)], venue="ieee")
            self.assertEqual(len(rep["flags"]), 1)
            self.assertEqual(rep["flags"][0]["severity"], "error")
            self.assertIn("missing_plot.pdf", rep["flags"][0]["message"])

    def test_sections_completeness_ml_conf_vs_fragment(self):
        incomplete_ml = "\n".join(
            [
                r"\documentclass{article}",
                r"\begin{document}",
                r"\section{Introduction}",
                r"Body text.",
                r"\end{document}",
            ]
        )
        complete_ml = "\n".join(
            [
                r"\documentclass{article}",
                r"\begin{document}",
                r"\begin{abstract}Summary.\end{abstract}",
                r"\section{Introduction}",
                r"\section{Limitations}",
                r"\section*{Broader Impact}",
                r"\end{document}",
            ]
        )
        fragment = r"\section{Method}" + "\n" + "Single-file fragment without begin document.\n"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            p_inc = root / "inc.tex"
            p_comp = root / "comp.tex"
            p_frag = root / "frag.tex"
            p_inc.write_text(incomplete_ml, encoding="utf-8")
            p_comp.write_text(complete_ml, encoding="utf-8")
            p_frag.write_text(fragment, encoding="utf-8")

            rep_inc = audit_latex.run_audit("sections", [str(p_inc)], venue="ml-conf")
            msgs = [f["message"] for f in rep_inc["flags"]]
            self.assertTrue(any("abstract" in m for m in msgs))
            self.assertTrue(any("Limitations" in m for m in msgs))
            self.assertTrue(any("Broader Impact" in m for m in msgs))

            rep_comp = audit_latex.run_audit("sections", [str(p_comp)], venue="ml-conf")
            self.assertEqual(rep_comp["flags"], [])

            rep_frag = audit_latex.run_audit("sections", [str(p_frag)], venue="ml-conf")
            self.assertEqual(rep_frag["flags"], [])

    def test_all_audit_passes_clean_ieee_manuscript_with_assets_and_abstract(self):
        tex = "\n".join(
            [
                r"\documentclass[conference]{IEEEtran}",
                r"\begin{document}",
                r"\begin{abstract}We evaluate a leakage-free skeleton benchmark.\end{abstract}",
                r"\section{Introduction}",
                r"See Fig.~\ref{fig:pipe} and \cite{Ref2025}.",
                r"\begin{figure}[t]",
                r"\includegraphics[width=\columnwidth]{fig1.pdf}",
                r"\caption{Overview of the two-stage skeleton fall detection benchmark pipeline across three group-disjoint datasets and CPU latency targets.}",
                r"\label{fig:pipe}",
                r"\end{figure}",
                r"\bibliographystyle{IEEEtran}",
                r"\bibliography{refs}",
                r"\end{document}",
            ]
        )
        bib = "@article{Ref2025,\n  author={J. Doe},\n  title={Benchmark},\n  journal={IEEE Access},\n  year={2025}\n}\n"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "fig1.pdf").write_bytes(b"%PDF-1.4")
            (root / "refs.bib").write_text(bib, encoding="utf-8")
            tex_p = root / "main.tex"
            tex_p.write_text(tex, encoding="utf-8")
            rep = audit_latex.run_audit("all", [str(tex_p)], venue="ieee")
            self.assertEqual(rep["flags"], [])

    def test_hygiene_catches_closing_think_and_commented_agent_trace(self):
        tex = "% normal LaTeX comment\n% [acpx] leaked tool trace\nText </think> tail.\n"
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "trace.tex"
            p.write_text(tex, encoding="utf-8")
            rep = audit_latex.run_audit("hygiene", [str(p)], venue="ieee")
            self.assertEqual(len(rep["flags"]), 2)

    def test_sections_follows_input_files_nested_braces_and_no_dup_bracket_todo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "fig_star.pdf").write_bytes(b"%PDF")
            (root / "sec_end.tex").write_text(
                r"\section{\emph{Discussion} and Limitations}" + "\n"
                + r"\subsection*{Societal and Broader Impact}" + "\n"
                + r"Body [TODO: fill ablation]." + "\n",
                encoding="utf-8",
            )
            main_tex = "\n".join(
                [
                    r"\documentclass{article}",
                    r"\begin{document}",
                    r"\begin{abstract}Clean abstract.\end{abstract}",
                    r"\includegraphics*{fig_star.pdf}",
                    r"\input{sec_end}",
                    r"\end{document}",
                ]
            )
            main_p = root / "main.tex"
            main_p.write_text(main_tex, encoding="utf-8")

            # Checking main.tex finds Limitations & Broader Impact inside \input{sec_end}
            rep_sec = audit_latex.run_audit("sections", [str(main_p)], venue="ml-conf")
            self.assertEqual(rep_sec["flags"], [])
            rep_assets = audit_latex.run_audit("assets", [str(main_p)], venue="ml-conf")
            self.assertEqual(rep_assets["flags"], [])

            # Scanning directory with 'all' flags [TODO: fill ablation] once (no duplicate syntax+hygiene)
            rep_all = audit_latex.run_audit("all", [str(root)], venue="ml-conf")
            todo_flags = [f for f in rep_all["flags"] if "TODO" in f["message"]]
            self.assertEqual(len(todo_flags), 1)

    def test_logs_groups_class_level_output_overfull_while_keeping_body_warnings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tex_p = root / "paper.tex"
            tex_p.write_text(r"\section{Intro}", encoding="utf-8")
            (root / "paper.log").write_text(
                "\n".join(
                    [
                        r"Overfull \hbox (505.12177pt too wide) has occurred while \output is active",
                        r"Overfull \hbox (505.12177pt too wide) has occurred while \output is active",
                        r"Overfull \hbox (14.25pt too wide) in paragraph at lines 42--45",
                        r"Overfull \hbox (505.12177pt too wide) has occurred while \output is active",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            rep = audit_latex.run_audit("logs", [str(tex_p)], venue="ieee", max_overfull_pt=10.0)
            infos = [f for f in rep["flags"] if f["severity"] == "info"]
            warns = [f for f in rep["flags"] if f["severity"] == "warning"]
            self.assertEqual(len(infos), 1)
            self.assertIn("Grouped 3 class-level", infos[0]["message"])
            self.assertEqual(len(warns), 1)
            self.assertIn("14.25pt", warns[0]["message"])

    def test_hygiene_flags_em_dash_in_prose_and_tables_as_warning(self):
        tex = "\n".join(
            [
                "% ---- comment banner ignored ----",
                "Numeric ranges 15.0--30.0 and single - in table stay clean.",
                "Prose em-dash---should warn.",
                "Table cell & --- \\\\",
                "Unicode em-dash \u2014 should also warn.",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "style.tex"
            p.write_text(tex, encoding="utf-8")
            rep = audit_latex.run_audit("hygiene", [str(p)], venue="ieee")
            self.assertEqual(len(rep["flags"]), 3)
            self.assertTrue(all(f["severity"] == "warning" for f in rep["flags"]))
            self.assertEqual([f["line"] for f in rep["flags"]], [3, 4, 5])


if __name__ == "__main__":
    unittest.main()
