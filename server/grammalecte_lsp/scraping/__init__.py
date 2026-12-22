"""Markup scraping module."""

from .base import (
    BaseScraper,
    PlainTextScraper,
    ScrapedAction,
    ScrapedDocument,
    ScrapedRange,
)
from .markdown import MarkdownScraper

__all__ = [
    "BaseScraper",
    "PlainTextScraper",
    "MarkdownScraper",
    "ScrapedAction",
    "ScrapedDocument",
    "ScrapedRange",
]
