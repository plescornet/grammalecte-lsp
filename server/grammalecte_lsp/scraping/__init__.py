"""Markup scraping module."""

from .base import (
    BaseScraper,
    DummyGenerator,
    PlainTextScraper,
    ScrapedAction,
    ScrapedDocument,
    ScrapedRange,
)
from .markdown import MarkdownScraper

__all__ = [
    "BaseScraper",
    "DummyGenerator",
    "PlainTextScraper",
    "MarkdownScraper",
    "ScrapedAction",
    "ScrapedDocument",
    "ScrapedRange",
]
