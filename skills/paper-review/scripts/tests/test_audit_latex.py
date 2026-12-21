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


if __name__ == "__main__":
    unittest.main()
