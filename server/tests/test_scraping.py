"""Tests for the scraping module."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from grammalecte_lsp.scraping import (
    DummyGenerator,
    MarkdownScraper,
    PlainTextScraper,
    ScrapedAction,
)


class TestDummyGenerator:
    def test_french_default(self):
        gen = DummyGenerator("fr")
        assert gen.generate() == "Jimmy-0"
        assert gen.generate() == "Jimmy-1"
        assert gen.generate() == "Jimmy-2"

    def test_french_plural(self):
        gen = DummyGenerator("fr")
        assert gen.generate(plural=True) == "Jimmys-0"

    def test_french_vowel(self):
        gen = DummyGenerator("fr")
        assert gen.generate(vowel=True) == "Ina-0"

    def test_english_default(self):
        gen = DummyGenerator("en")
        assert gen.generate() == "Dummy0"
        assert gen.generate() == "Dummy1"

    def test_reset(self):
        gen = DummyGenerator("fr")
        gen.generate()
        gen.generate()
        gen.reset()
        assert gen.generate() == "Jimmy-0"


class TestPlainTextScraper:
    def test_noop(self):
        scraper = PlainTextScraper()
        text = "Bonjour le monde. Je veut du fromage."
        result = scraper.scrape(text)
        assert result.scraped_text == text
        assert len(result.ranges) == 0

    def test_length_preserved(self):
        scraper = PlainTextScraper()
        text = "Line 1\nLine 2\nLine 3"
        result = scraper.scrape(text)
        assert len(result.scraped_text) == len(text)


class TestMarkdownScraper:
    def setup_method(self):
        self.scraper = MarkdownScraper()

    def test_length_preserved(self):
        text = "# Title\n\nSome text with `code` and [link](http://example.com)."
        result = self.scraper.scrape(text)
        assert len(result.scraped_text) == len(text)

    def test_fenced_code_block_ignored(self):
        text = "Before\n\n```python\ncode = 'ignore me'\n```\n\nAfter"
        result = self.scraper.scrape(text)
        # The code block content should be blanked
        assert "ignore me" not in result.scraped_text
        assert any(r.element_type == "code_block_fenced" for r in result.ranges)

    def test_inline_code_uses_dummy(self):
        text = "Some `inline code` here"
        result = self.scraper.scrape(text)
        # Inline code content should be replaced by a dummy word
        assert "inline code" not in result.scraped_text
        assert "Jimmy-" in result.scraped_text
        code_range = next(r for r in result.ranges if r.element_type == "code_inline")
        assert code_range.action == ScrapedAction.DUMMY

    def test_inline_math_uses_dummy(self):
        text = "Complexity is $\\mathcal{O}(n)$ here"
        result = self.scraper.scrape(text)
        assert "mathcal" not in result.scraped_text
        assert "Jimmy-" in result.scraped_text
        math_range = next(r for r in result.ranges if r.element_type == "math_inline")
        assert math_range.action == ScrapedAction.DUMMY

    def test_display_math_ignored(self):
        text = "Before\n\n$$\\frac{a}{b}$$\n\nAfter"
        result = self.scraper.scrape(text)
        assert "frac" not in result.scraped_text
        math_range = next(r for r in result.ranges if r.element_type == "math_display")
        assert math_range.action == ScrapedAction.IGNORE

    def test_is_ignored(self):
        # Use an IGNORE-action element (image) for this test
        text = "Some ![alt](url) here"
        result = self.scraper.scrape(text)
        img_range = next(r for r in result.ranges if r.element_type == "image")
        assert result.is_ignored(img_range.start, img_range.end)
        assert not result.is_ignored(0, 2)

    def test_is_ignored_returns_false_for_dummy(self):
        # DUMMY ranges are not "ignored" — they're replaced with words
        text = "Some `code` here"
        result = self.scraper.scrape(text)
        code_range = next(r for r in result.ranges if r.element_type == "code_inline")
        assert code_range.action == ScrapedAction.DUMMY
        assert not result.is_ignored(code_range.start, code_range.end)
        # But overlaps_scraped should still detect it
        assert result.overlaps_scraped(code_range.start, code_range.end)

    def test_link_url_ignored_text_kept(self):
        text = "A [link text](http://example.com) here"
        result = self.scraper.scrape(text)
        # Link text should be preserved
        assert "link text" in result.scraped_text
        # URL should be blanked
        assert "http://example.com" not in result.scraped_text
        assert any(r.element_type == "link_url" for r in result.ranges)

    def test_image_ignored(self):
        text = "An ![alt text](http://example.com/img.png) here"
        result = self.scraper.scrape(text)
        assert "alt text" not in result.scraped_text
        assert "http://example.com" not in result.scraped_text
        assert any(r.element_type == "image" for r in result.ranges)

    def test_html_tags_ignored_content_kept(self):
        text = "Some <b>bold text</b> here"
        result = self.scraper.scrape(text)
        # Content should be preserved
        assert "bold text" in result.scraped_text
        # Tags should be blanked
        assert "<b>" not in result.scraped_text
        assert "</b>" not in result.scraped_text

    def test_html_comment_ignored(self):
        text = "Before <!-- secret comment --> after"
        result = self.scraper.scrape(text)
        assert "secret comment" not in result.scraped_text
        assert any(r.element_type == "html_comment" for r in result.ranges)

    def test_front_matter_ignored(self):
        text = "---\ntitle: Test\nauthor: Me\n---\n\n# Content"
        result = self.scraper.scrape(text)
        assert "title: Test" not in result.scraped_text
        assert "# Content" in result.scraped_text
        assert any(r.element_type == "front_matter" for r in result.ranges)

    def test_reference_definition_ignored(self):
        text = "Text with [ref] link.\n\n[ref]: http://example.com"
        result = self.scraper.scrape(text)
        assert "http://example.com" not in result.scraped_text
        assert any(r.element_type == "link_reference_def" for r in result.ranges)

    def test_overlaps_scraped(self):
        text = "Some `code` here"
        result = self.scraper.scrape(text)
        code_range = next(r for r in result.ranges if r.element_type == "code_inline")
        # Should detect overlap
        assert result.overlaps_scraped(code_range.start, code_range.end)
        assert result.overlaps_scraped(code_range.start - 1, code_range.start + 1)
        # Should not detect overlap outside
        assert not result.overlaps_scraped(0, 2)

    def test_multiple_code_blocks(self):
        text = "```\nblock1\n```\nmiddle\n```\nblock2\n```"
        result = self.scraper.scrape(text)
        assert "block1" not in result.scraped_text
        assert "block2" not in result.scraped_text
        assert "middle" in result.scraped_text
        fenced = [r for r in result.ranges if r.element_type == "code_block_fenced"]
        assert len(fenced) == 2

    def test_table_rows_ignored(self):
        text = "| Col1 | Col2 |\n|------|------|\n| A    | B    |"
        result = self.scraper.scrape(text)
        assert "Col1" not in result.scraped_text
        assert "A" not in result.scraped_text
        tables = [r for r in result.ranges if r.element_type == "table_row"]
        assert len(tables) == 3

    def test_table_with_math_ignored(self):
        text = "| Formula |\n|---------|\n| $x^2$ |"
        result = self.scraper.scrape(text)
        # Entire table is blanked, math inside is not separately scraped
        assert "x^2" not in result.scraped_text
        assert any(r.element_type == "table_row" for r in result.ranges)

    def test_list_markers_blanked_content_kept(self):
        text = "- Item one\n- Item two\n  - Nested item"
        result = self.scraper.scrape(text)
        assert "Item one" in result.scraped_text
        assert "Item two" in result.scraped_text
        assert "Nested item" in result.scraped_text
        markers = [r for r in result.ranges if r.element_type == "list_marker"]
        assert len(markers) == 3

    def test_ordered_list_markers(self):
        text = "1. First\n2. Second"
        result = self.scraper.scrape(text)
        assert "First" in result.scraped_text
        assert "Second" in result.scraped_text
        markers = [r for r in result.ranges if r.element_type == "list_marker"]
        assert len(markers) == 2

    def test_blockquote_marker_blanked_content_kept(self):
        text = "> Quoted text here"
        result = self.scraper.scrape(text)
        assert "Quoted text here" in result.scraped_text
        assert result.scraped_text.startswith("  ")
        bq = [r for r in result.ranges if r.element_type == "blockquote_marker"]
        assert len(bq) == 1

    def test_nested_blockquote(self):
        text = "> > Deep quote"
        result = self.scraper.scrape(text)
        assert "Deep quote" in result.scraped_text
        bq = [r for r in result.ranges if r.element_type == "blockquote_marker"]
        assert len(bq) == 1

    def test_lazy_continuation_indent_blanked(self):
        text = "- Item\n  continuation line"
        result = self.scraper.scrape(text)
        assert "continuation line" in result.scraped_text
        lazy = [r for r in result.ranges if r.element_type == "lazy_continuation_indent"]
        assert len(lazy) == 1

    def test_math_comparison_operators_not_scraped(self):
        # $<$ and $> are comparison operators, not math
        text = "langage SMS (tq / mq / $<$ au milieu)"
        result = self.scraper.scrape(text)
        assert "$<$" in result.scraped_text  # NOT scraped as math
        math = [r for r in result.ranges if r.element_type == "math_inline"]
        assert len(math) == 0

    def test_math_real_expression_scraped(self):
        text = "Soit $x^2$ positif."
        result = self.scraper.scrape(text)
        assert "x^2" not in result.scraped_text
        # $x^2$ is 5 chars, "Jimmy-0" (7 chars) is truncated to "Jimmy"
        assert "Jimmy" in result.scraped_text
        math = [r for r in result.ranges if r.element_type == "math_inline"]
        assert len(math) == 1

    def test_table_cell_segments_extracted(self):
        text = "| Acronyme | Signification |\n|------|----------------|\n| AJ     | À justifier    |"
        result = self.scraper.scrape(text)
        # Cell segments should be extracted (header + data row, not separator)
        assert len(result.cell_segments) == 4  # Acronyme, Signification, AJ, À justifier
        texts = [s.text for s in result.cell_segments]
        assert "Acronyme" in texts
        assert "Signification" in texts
        assert "AJ" in texts
        assert "À justifier" in texts

    def test_table_cell_segment_offsets_accurate(self):
        text = "| AJ     | À justifier    |"
        result = self.scraper.scrape(text)
        assert len(result.cell_segments) == 2
        for seg in result.cell_segments:
            # The original text at the mapped offset should match the cell text
            original = text[seg.original_start:seg.original_end]
            assert original == seg.text, f"Mismatch: {repr(original)} != {repr(seg.text)}"

    def test_table_separator_row_no_cell_segments(self):
        text = "|------|----------------|"
        result = self.scraper.scrape(text)
        # Separator rows should not produce cell segments
        assert len(result.cell_segments) == 0

    def test_table_cells_checked_independently(self):
        """Each cell is a separate segment — content doesn't bleed between cells."""
        text = "| TU       | Problème de type unit |"
        result = self.scraper.scrape(text)
        assert len(result.cell_segments) == 2
        texts = [s.text for s in result.cell_segments]
        assert texts[0] == "TU"
        assert texts[1] == "Problème de type unit"
        # The segments are independent — "TU" is not part of "Problème..." text


class TestLatexScraper:
    def setup_method(self):
        from grammalecte_lsp.scraping import LatexScraper
        self.scraper = LatexScraper()

    def test_length_preserved(self):
        text = "\\section{Intro}\\nSome text with \\textbf{bold}."
        result = self.scraper.scrape(text)
        assert len(result.scraped_text) == len(text)

    def test_comment_ignored(self):
        text = "Text before % comment here\nText after"
        result = self.scraper.scrape(text)
        assert "comment here" not in result.scraped_text
        assert "Text before" in result.scraped_text
        assert "Text after" in result.scraped_text
        assert any(r.element_type == "comment" for r in result.ranges)

    def test_escaped_percent_not_comment(self):
        text = "50\\% of text"
        result = self.scraper.scrape(text)
        assert "50" in result.scraped_text
        assert "%" in result.scraped_text
        comments = [r for r in result.ranges if r.element_type == "comment"]
        assert len(comments) == 0

    def test_unknown_command_name_blanked_content_kept(self):
        text = "\\textbf{bold text} here"
        result = self.scraper.scrape(text)
        assert "textbf" not in result.scraped_text
        assert "bold text" in result.scraped_text
        assert any(r.element_type == "latex_command_name" for r in result.ranges)

    def test_known_command_ignore(self):
        text = "\\documentclass{article}"
        result = self.scraper.scrape(text)
        assert "documentclass" not in result.scraped_text
        assert "article" not in result.scraped_text
        cmd = next(r for r in result.ranges if r.element_type == "latex_command")
        assert cmd.action == ScrapedAction.IGNORE

    def test_known_command_dummy(self):
        text = "See \\cite{dupont2023} for details"
        result = self.scraper.scrape(text)
        assert "cite" not in result.scraped_text
        assert "dupont2023" not in result.scraped_text
        assert "Jimmy-" in result.scraped_text
        cmd = next(r for r in result.ranges if r.element_type == "latex_command")
        assert cmd.action == ScrapedAction.DUMMY

    def test_ref_command_dummy(self):
        text = "See \\ref{fig:main} for details"
        result = self.scraper.scrape(text)
        assert "fig:main" not in result.scraped_text
        assert "Jimmy-" in result.scraped_text

    def test_inline_math_dollar_dummy(self):
        text = "Formula $E = mc^2$ here"
        result = self.scraper.scrape(text)
        assert "E = mc^2" not in result.scraped_text
        assert "Jimmy-" in result.scraped_text
        math = next(r for r in result.ranges if r.element_type == "math_inline")
        assert math.action == ScrapedAction.DUMMY

    def test_inline_math_paren_dummy(self):
        text = "Formula \\(a^2 + b^2\\) here"
        result = self.scraper.scrape(text)
        assert "a^2 + b^2" not in result.scraped_text
        assert "Jimmy-" in result.scraped_text

    def test_display_math_ignored(self):
        text = "Before $$E = mc^2$$ after"
        result = self.scraper.scrape(text)
        assert "E = mc^2" not in result.scraped_text
        math = next(r for r in result.ranges if r.element_type == "math_display")
        assert math.action == ScrapedAction.IGNORE

    def test_math_environment_ignored(self):
        text = "\\begin{equation}\nE = mc^2\n\\end{equation}"
        result = self.scraper.scrape(text)
        assert "E = mc^2" not in result.scraped_text
        assert any(r.element_type == "math_env_begin" for r in result.ranges)

    def test_verbatim_environment_ignored(self):
        text = "\\begin{verbatim}\ncode here\n\\end{verbatim}"
        result = self.scraper.scrape(text)
        assert "code here" not in result.scraped_text
        assert any(r.element_type == "verbatim_env_begin" for r in result.ranges)

    def test_begin_end_unknown_env_content_kept(self):
        text = "\\begin{itemize}\n\\item First\n\\end{itemize}"
        result = self.scraper.scrape(text)
        assert "itemize" not in result.scraped_text
        assert "First" in result.scraped_text
        assert any(r.element_type == "env_begin" for r in result.ranges)
        assert any(r.element_type == "env_end" for r in result.ranges)

    def test_item_blanked(self):
        text = "\\item First point"
        result = self.scraper.scrape(text)
        assert "item" not in result.scraped_text
        assert "First point" in result.scraped_text
        assert any(r.element_type == "item" for r in result.ranges)

    def test_item_with_optional_label(self):
        text = "\\item[Label] First point"
        result = self.scraper.scrape(text)
        assert "item" not in result.scraped_text
        assert "Label" not in result.scraped_text
        assert "First point" in result.scraped_text

    def test_orphan_braces_blanked(self):
        text = "\\section{Title}"
        result = self.scraper.scrape(text)
        assert "{" not in result.scraped_text
        assert "}" not in result.scraped_text
        assert "Title" in result.scraped_text

    def test_tilde_replaced_with_space(self):
        text = "citation~\\cite{ref}"
        result = self.scraper.scrape(text)
        assert "~" not in result.scraped_text

    def test_usepackage_ignored(self):
        text = "\\usepackage[french]{babel}"
        result = self.scraped_text = self.scraper.scrape(text)
        assert "usepackage" not in result.scraped_text
        assert "french" not in result.scraped_text
        assert "babel" not in result.scraped_text

    def test_nested_braces_in_arguments(self):
        text = "\\textbf{bold {nested} text}"
        result = self.scraper.scrape(text)
        assert "textbf" not in result.scraped_text
        assert "bold" in result.scraped_text
        assert "nested" in result.scraped_text
        assert "text" in result.scraped_text

    def test_multiple_commands(self):
        text = "\\section{Intro} Some \\emph{italic} and \\cite{ref}."
        result = self.scraper.scrape(text)
        assert "section" not in result.scraped_text
        assert "emph" not in result.scraped_text
        assert "cite" not in result.scraped_text
        assert "Intro" in result.scraped_text
        assert "italic" in result.scraped_text
        assert "Some" in result.scraped_text

    # --- User config tests (Phase 3) ---

    def test_user_command_override_ignore(self):
        """User can set a custom command to 'ignore'."""
        from grammalecte_lsp.scraping import LatexScraper
        scraper = LatexScraper(config={"latexCommands": {"\\zcref{}": "ignore"}})
        text = "Voir \\zcref{cha:LP} pour details"
        result = scraper.scrape(text)
        assert "zcref" not in result.scraped_text
        assert "cha:LP" not in result.scraped_text
        assert "Voir" in result.scraped_text
        assert "pour details" in result.scraped_text

    def test_user_command_override_dummy(self):
        """User can set a custom command to 'dummy'."""
        from grammalecte_lsp.scraping import LatexScraper
        scraper = LatexScraper(config={"latexCommands": {"\\DPR{}": "dummy"}})
        text = "La strategie \\DPR{} est efficace"
        result = scraper.scrape(text)
        assert "DPR" not in result.scraped_text
        assert "Jimmy-" in result.scraped_text
        assert "La strategie" in result.scraped_text
        assert "est efficace" in result.scraped_text

    def test_user_command_override_default(self):
        """User can set a known command to 'default' (keep args)."""
        from grammalecte_lsp.scraping import LatexScraper
        # \cite is Dummy by default, user overrides to 'default' (keep arg content)
        scraper = LatexScraper(config={"latexCommands": {"\\cite{}": "default"}})
        text = "Voir \\cite{dupont2023} pour details"
        result = scraper.scrape(text)
        assert "cite" not in result.scraped_text
        # With 'default', the argument content is kept (braces blanked)
        assert "dupont2023" in result.scraped_text

    def test_user_command_with_optional_arg(self):
        """User config supports prototypes with optional args []."""
        from grammalecte_lsp.scraping import LatexScraper
        scraper = LatexScraper(config={"latexCommands": {"\\mycmd[]{}": "ignore"}})
        text = "Text \\mycmd[opt]{arg} after"
        result = scraper.scrape(text)
        assert "mycmd" not in result.scraped_text
        assert "opt" not in result.scraped_text
        assert "arg" not in result.scraped_text
        assert "Text" in result.scraped_text
        assert "after" in result.scraped_text

    def test_user_command_case_insensitive_action(self):
        """Action names are case-insensitive."""
        from grammalecte_lsp.scraping import LatexScraper
        scraper = LatexScraper(config={"latexCommands": {"\\foo{}": "DUMMY"}})
        text = "A \\foo{bar} B"
        result = scraper.scrape(text)
        assert "foo" not in result.scraped_text
        assert "bar" not in result.scraped_text
        assert "Jimmy-" in result.scraped_text

    def test_user_environment_override_ignore(self):
        """User can set a custom environment to 'ignore'."""
        from grammalecte_lsp.scraping import LatexScraper
        scraper = LatexScraper(config={"latexEnvironments": {"competences": "ignore"}})
        text = "\\begin{competences}\nSavoir faire des choses\n\\end{competences}\nTexte normal."
        result = scraper.scrape(text)
        assert "Savoir faire" not in result.scraped_text
        assert "Texte normal" in result.scraped_text

    def test_user_environment_override_default(self):
        """User can set an environment to 'default' (keep content)."""
        from grammalecte_lsp.scraping import LatexScraper
        # verbatim is Ignore by default, user overrides to 'default'
        scraper = LatexScraper(config={"latexEnvironments": {"myenv": "default"}})
        text = "\\begin{myenv}\nContenu a verifier\n\\end{myenv}"
        result = scraper.scrape(text)
        assert "myenv" not in result.scraped_text
        assert "Contenu a verifier" in result.scraped_text

    def test_user_config_does_not_affect_defaults(self):
        """User config for one command doesn't affect other defaults."""
        from grammalecte_lsp.scraping import LatexScraper
        scraper = LatexScraper(config={"latexCommands": {"\\zcref{}": "ignore"}})
        # \cite should still be Dummy (default)
        text = "Voir \\cite{ref} et \\zcref{label}"
        result = scraper.scrape(text)
        assert "cite" not in result.scraped_text
        assert "ref" not in result.scraped_text  # \cite still Dummy
        assert "Jimmy-" in result.scraped_text
        assert "zcref" not in result.scraped_text
        assert "label" not in result.scraped_text  # \zcref is Ignore
