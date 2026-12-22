"""Markup scraping with offset preservation.

The core strategy: replace ignored markup elements with spaces of the SAME
length, so that offsets in the scraped text map 1:1 to offsets in the
original document. No offset mapping table needed.

For elements where content should be preserved (e.g. link text in Markdown),
only the markup syntax is blanked out, not the content.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ScrapedAction(Enum):
    """How to handle a markup element."""

    DEFAULT = "default"  # Keep content, blank markup syntax
    IGNORE = "ignore"  # Blank everything (markup + content)
    DUMMY = "dummy"  # Replace with a dummy word (preserves sentence flow)


@dataclass
class ScrapedRange:
    """A range in the original document that was modified during scraping."""

    start: int
    end: int
    action: ScrapedAction
    element_type: str  # e.g. "code_block", "link_url", "latex_command"


@dataclass
class ScrapedDocument:
    """Result of scraping a document."""

    original_text: str
    scraped_text: str  # Same length as original_text
    ranges: list[ScrapedRange] = field(default_factory=list)

    def is_ignored(self, start: int, end: int) -> bool:
        """Check if a range overlaps with an IGNORE-action range."""
        for r in self.ranges:
            if r.action == ScrapedAction.IGNORE:
                if start < r.end and end > r.start:
                    return True
        return False

    def overlaps_scraped(self, start: int, end: int) -> bool:
        """Check if a range overlaps with ANY scraped range.

        Used to filter errors caused by blanking artifacts (e.g. Grammalecte
        flagging the spaces we inserted as 'surnumerary spaces').
        """
        for r in self.ranges:
            if start < r.end and end > r.start:
                return True
        return False


class BaseScraper:
    """Base class for document scrapers."""

    def scrape(self, text: str) -> ScrapedDocument:
        """Scrape a document, returning a ScrapedDocument.

        The scraped_text MUST have the same length as the input text.
        """
        raise NotImplementedError

    @staticmethod
    def _blank(text: str, start: int, end: int) -> str:
        """Replace a range with spaces, preserving length."""
        return text[:start] + " " * (end - start) + text[end:]

    @staticmethod
    def _blank_with_dummy(text: str, start: int, end: int, dummy: str) -> str:
        """Replace a range with a dummy word padded with spaces."""
        length = end - start
        if len(dummy) >= length:
            replacement = dummy[:length]
        else:
            replacement = dummy + " " * (length - len(dummy))
        return text[:start] + replacement + text[end:]


class PlainTextScraper(BaseScraper):
    """No-op scraper for plain text documents."""

    def scrape(self, text: str) -> ScrapedDocument:
        return ScrapedDocument(original_text=text, scraped_text=text)
