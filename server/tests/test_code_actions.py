"""Tests for code action helpers."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from grammalecte_lsp.server import _is_dictionary_word


class TestIsDictionaryWord:
    def test_simple_words(self):
        assert _is_dictionary_word("fromage")
        assert _is_dictionary_word("MP")
        assert _is_dictionary_word("VHDL")

    def test_words_with_digits(self):
        assert _is_dictionary_word("MP2I")
        assert _is_dictionary_word("COVID19")
        assert _is_dictionary_word("BTS2")

    def test_words_with_apostrophes_and_hyphens(self):
        assert _is_dictionary_word("aujourd'hui")
        assert _is_dictionary_word("aujourd’hui")
        assert _is_dictionary_word("arc-en-ciel")

    def test_rejects_non_words(self):
        assert not _is_dictionary_word("")
        assert not _is_dictionary_word("   ")
        assert not _is_dictionary_word("deux mots")
        assert not _is_dictionary_word("chien,")
        assert not _is_dictionary_word("123")
        assert not _is_dictionary_word("---")
        assert not _is_dictionary_word("'")
