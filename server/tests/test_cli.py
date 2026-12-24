"""Tests for CLI helpers."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from grammalecte_lsp.server import _detect_language_id


class TestDetectLanguageId:
    def test_markdown(self):
        assert _detect_language_id(Path("doc.md")) == "markdown"
        assert _detect_language_id(Path("doc.markdown")) == "markdown"

    def test_latex(self):
        assert _detect_language_id(Path("doc.tex")) == "latex"
        assert _detect_language_id(Path("doc.latex")) == "latex"

    def test_case_insensitive(self):
        assert _detect_language_id(Path("doc.TEX")) == "latex"
        assert _detect_language_id(Path("doc.MD")) == "markdown"

    def test_plaintext_default(self):
        assert _detect_language_id(Path("doc.txt")) == "plaintext"
        assert _detect_language_id(Path("doc.rst")) == "plaintext"
        assert _detect_language_id(Path("doc")) == "plaintext"
