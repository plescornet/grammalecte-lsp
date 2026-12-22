"""Tests for the Grammalecte checker wrapper."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

from grammalecte_lsp.checker import GrammalecteChecker


@pytest.fixture(scope="module")
def checker():
    c = GrammalecteChecker()
    if not c.ensure_installed():
        pytest.skip("Grammalecte not available")
    return c


class TestGrammalecteChecker:
    def test_available(self, checker):
        assert checker.is_available

    def test_detects_conjugation_error(self, checker):
        errors = checker.check_text("Je veut du fromage.")
        assert len(errors) >= 1
        assert any("veut" in checker.check_text("Je veut du fromage.")[0].message or
                    e.rule_id.startswith("g2__conj") for e in errors)

    def test_detects_doublon(self, checker):
        errors = checker.check_text("Il est est compliquer.")
        assert any(e.rule_id == "doublon" for e in errors)

    def test_detects_spelling(self, checker):
        errors = checker.check_text("Ce mot est unknownword.")
        assert any(e.is_spelling for e in errors)

    def test_no_errors_on_correct_text(self, checker):
        errors = checker.check_text("Bonjour, comment allez-vous ?")
        # May have nbsp warnings but no conjugation/doublon errors
        assert not any(e.rule_id == "doublon" for e in errors)
        assert not any(e.rule_id.startswith("g2__conj") for e in errors)

    def test_offsets_are_accurate(self, checker):
        text = "Je veut du fromage."
        errors = checker.check_text(text)
        for e in errors:
            # The error text at the given offset should be non-empty
            assert 0 <= e.start < e.end <= len(text)

    def test_custom_dictionary_filters_spelling(self, checker):
        text = "Ce mot est blorptastic."
        errors_before = checker.check_text(text)
        assert any(e.is_spelling and "blorptastic" in e.message for e in errors_before)

        checker.add_to_dictionary("blorptastic")
        errors_after = checker.check_text(text)
        assert not any(e.is_spelling and "blorptastic" in e.message for e in errors_after)

    def test_disable_rule(self, checker):
        text = "Il est est compliquer."
        errors_before = checker.check_text(text)
        assert any(e.rule_id == "doublon" for e in errors_before)

        checker.disable_rule("doublon")
        errors_after = checker.check_text(text)
        assert not any(e.rule_id == "doublon" for e in errors_after)

        # Re-enable for other tests
        checker.enable_rule("doublon")

    def test_paragraph_splitting(self, checker):
        text = "Première phrase.\n\nDeuxième phrase avec erreur: je veut."
        errors = checker.check_text(text)
        # Should find the error in the second paragraph
        assert len(errors) >= 1
        # The error offset should be after the first paragraph
        conjugation_errors = [e for e in errors if e.rule_id.startswith("g2__conj")]
        if conjugation_errors:
            assert conjugation_errors[0].start > len("Première phrase.\n\n")

    def test_multiple_paragraphs(self, checker):
        text = "Je veutici.\n\nIl est est la.\n\nTout va bien."
        errors = checker.check_text(text)
        # Should find errors in first two paragraphs
        assert len(errors) >= 2
