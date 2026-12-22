"""Markup scraping with offset preservation.

Two strategies for handling markup elements:

1. **IGNORE** — replace with spaces of the same length. Used for elements
   that are not part of the sentence flow (code blocks, URLs, images).

2. **DUMMY** — replace with a language-aware dummy word (e.g. "Jimmy-0" for
   French, inspired by ltex-ls) padded with spaces to preserve length.
   Used for elements that act as words in the sentence (inline code, math).
   This preserves grammatical structure for the checker.

In both cases, the scraped text has the SAME length as the original,
so offsets map 1:1 — no offset mapping table needed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ScrapedAction(Enum):
    """How to handle a markup element."""

    DEFAULT = "default"  # Keep content, blank markup syntax
    IGNORE = "ignore"  # Blank everything with spaces (markup + content)
    DUMMY = "dummy"  # Replace with a dummy word (preserves sentence flow)


class DummyGenerator:
    """Generates language-aware dummy words, inspired by ltex-ls.

    ltex-ls uses "Jimmy-N" for French, "Dummy-N" for English, etc.
    Dummy words are proper nouns that don't trigger grammar rules.
    """

    def __init__(self, language: str = "fr") -> None:
        self.language = language.lower()
        self._counter = 0

    def reset(self) -> None:
        """Reset the counter (call before each document scrape)."""
        self._counter = 0

    def generate(self, plural: bool = False, vowel: bool = False) -> str:
        """Generate the next dummy word.

        Args:
            plural: If True, generate a plural form (for plural contexts).
            vowel: If True, generate a vowel-starting form (for elision
                   contexts like "l'" in French).
        """
        n = self._counter
        self._counter += 1

        if self.language == "fr":
            if plural:
                return f"Jimmys-{n}"
            if vowel:
                return f"Ina-{n}"
            return f"Jimmy-{n}"

        # Default (English-style)
        if plural:
            return f"Dummies{n}"
        if vowel:
            return f"Ina{n}"
        return f"Dummy{n}"


@dataclass
class ScrapedRange:
    """A range in the original document that was modified during scraping."""

    start: int
    end: int
    action: ScrapedAction
    element_type: str  # e.g. "code_block", "link_url", "latex_command"


@dataclass
class CellSegment:
    """A table cell's text content, extracted for independent checking.

    Table cells are checked as independent text segments so that content
    from adjacent cells doesn't interfere with each other's grammar analysis
    (e.g. an acronym in cell 1 being read as a word in cell 2's sentence).
    """

    original_start: int  # offset in original document where trimmed text starts
    original_end: int  # offset in original document where trimmed text ends
    text: str  # the trimmed cell text


@dataclass
class ScrapedDocument:
    """Result of scraping a document."""

    original_text: str
    scraped_text: str  # Same length as original_text
    ranges: list[ScrapedRange] = field(default_factory=list)
    cell_segments: list[CellSegment] = field(default_factory=list)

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
        flagging the spaces we inserted as 'surnumerary spaces', or flagging
        dummy words as unknown words).
        """
        for r in self.ranges:
            if start < r.end and end > r.start:
                return True
        return False


class BaseScraper:
    """Base class for document scrapers."""

    def __init__(self, language: str = "fr") -> None:
        self.dummy_generator = DummyGenerator(language)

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
        """Replace a range with a dummy word padded with spaces.

        The dummy word is placed at the start of the range, followed by
        spaces to fill the remaining length. If the dummy is longer than
        the range, it is truncated.
        """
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
