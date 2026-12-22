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
