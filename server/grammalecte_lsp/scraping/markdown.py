"""Markdown scraper: blanks out code blocks, URLs, HTML tags, etc.

Uses regex-based parsing for speed. The scraped text preserves the exact
length of the original, so offsets map 1:1.
"""

from __future__ import annotations

import re

from .base import BaseScraper, ScrapedAction, ScrapedDocument, ScrapedRange


class MarkdownScraper(BaseScraper):
    """Scraper for Markdown documents.

    Handles:
    - Fenced code blocks (``` ... ``` and ~~~ ... ~~~)
    - Indented code blocks (4+ spaces or tab)
    - Inline code (`...`)
    - Link URLs [text](url) — keeps text, blanks URL
    - Images ![alt](url) — blanks entirely
    - Reference definitions [ref]: url — blanks entirely
    - HTML tags <...> — blanks tag, keeps content
    - YAML front matter (--- ... ---) — blanks entirely
    """

    def __init__(self, config: Optional[dict] = None) -> None:
        self.config = config or {}
        self._dummy_counter = 0

    def _next_dummy(self) -> str:
        self._dummy_counter += 1
        return f"Dummy{self._dummy_counter}"

    def scrape(self, text: str) -> ScrapedDocument:
        result = ScrapedDocument(original_text=text, scraped_text=text)
        scraped = text

        # Order matters: process largest structures first
        scraped = self._scrape_front_matter(scraped, result)
        scraped = self._scrape_fenced_code_blocks(scraped, result)
        scraped = self._scrape_indented_code_blocks(scraped, result)
        scraped = self._scrape_inline_code(scraped, result)
        scraped = self._scrape_images(scraped, result)
        scraped = self._scrape_link_urls(scraped, result)
        scraped = self._scrape_reference_definitions(scraped, result)
        scraped = self._scrape_html_tags(scraped, result)
        scraped = self._scrape_html_comments(scraped, result)

        result.scraped_text = scraped
        return result

    def _scrape_front_matter(
        self, text: str, result: ScrapedDocument
    ) -> str:
        """Blank YAML front matter (--- ... ---) at the start of the document."""
        if not text.startswith("---"):
            return text

        match = re.match(r"^---\n.*?\n---\n?", text, re.DOTALL)
        if match:
            start, end = match.span()
            result.ranges.append(
                ScrapedRange(start, end, ScrapedAction.IGNORE, "front_matter")
            )
            return self._blank(text, start, end)
        return text

    def _scrape_fenced_code_blocks(
        self, text: str, result: ScrapedDocument
    ) -> str:
        """Blank fenced code blocks (``` ... ``` or ~~~ ... ~~~)."""
        pattern = re.compile(
            r"^( {0,3})(`{3,}|~{3,})[^\n]*\n.*?^\1\2[^\n]*$",
            re.MULTILINE | re.DOTALL,
        )

        def replace(match: re.Match) -> str:
            start, end = match.span()
            result.ranges.append(
                ScrapedRange(start, end, ScrapedAction.IGNORE, "code_block_fenced")
            )
            return " " * (end - start)

        return pattern.sub(replace, text)

    def _scrape_indented_code_blocks(
        self, text: str, result: ScrapedDocument
    ) -> str:
        """Blank indented code blocks (4+ spaces or tab at line start).

        Only matches contiguous blocks of indented lines, not single
        indented lines inside paragraphs. Skips lines already blanked
        by fenced code block scraping.
        """
        lines = text.split("\n")
        result_lines = list(lines)
        in_block = False
        block_start = 0
        offset = 0
        offsets = []

        for line in lines:
            offsets.append(offset)
            offset += len(line) + 1

        # Build a set of line indices already covered by IGNORE ranges
        already_ignored: set[int] = set()
        for r in result.ranges:
            if r.action == ScrapedAction.IGNORE:
                for i, off in enumerate(offsets):
                    line_end = off + len(lines[i])
                    if off < r.end and line_end > r.start:
                        already_ignored.add(i)

        i = 0
        while i < len(lines):
            if i in already_ignored:
                i += 1
                continue

            line = lines[i]
            is_indented = line.startswith("    ") or line.startswith("\t")
            is_blank = not line.strip()

            if is_indented and not in_block:
                # Check if previous line is blank or start of doc
                if i == 0 or not lines[i - 1].strip():
                    in_block = True
                    block_start = i
            elif in_block:
                if is_blank:
                    # Blank line might be part of the block, look ahead
                    j = i + 1
                    while j < len(lines) and not lines[j].strip():
                        j += 1
                    if j < len(lines) and (
                        lines[j].startswith("    ") or lines[j].startswith("\t")
                    ):
                        i = j - 1  # Continue block
                    else:
                        # End of block
                        self._blank_line_range(
                            result_lines, lines, offsets, block_start, i, result
                        )
                        in_block = False
                elif not is_indented:
                    self._blank_line_range(
                        result_lines, lines, offsets, block_start, i, result
                    )
                    in_block = False

            i += 1

        if in_block:
            self._blank_line_range(
                result_lines, lines, offsets, block_start, len(lines), result
            )

        return "\n".join(result_lines)

    def _blank_line_range(
        self,
        result_lines: list[str],
        lines: list[str],
        offsets: list[int],
        start_line: int,
        end_line: int,
        result: ScrapedDocument,
    ) -> None:
        """Blank a range of lines in result_lines and record the range."""
        start_offset = offsets[start_line]
        if end_line < len(lines):
            end_offset = offsets[end_line]
        else:
            end_offset = offsets[-1] + len(lines[-1]) if lines else 0

        for i in range(start_line, min(end_line, len(result_lines))):
            result_lines[i] = " " * len(lines[i])

        result.ranges.append(
            ScrapedRange(start_offset, end_offset, ScrapedAction.IGNORE, "code_block_indented")
        )

    def _scrape_inline_code(self, text: str, result: ScrapedDocument) -> str:
        """Blank inline code (`...`)."""
        pattern = re.compile(r"`+[^`\n]+`+")

        def replace(match: re.Match) -> str:
            start, end = match.span()
            result.ranges.append(
                ScrapedRange(start, end, ScrapedAction.IGNORE, "code_inline")
            )
            return " " * (end - start)

        return pattern.sub(replace, text)

    def _scrape_images(self, text: str, result: ScrapedDocument) -> str:
        """Blank images ![alt](url) entirely."""
        pattern = re.compile(r"!\[[^\]]*\]\([^)]*\)")

        def replace(match: re.Match) -> str:
            start, end = match.span()
            result.ranges.append(
                ScrapedRange(start, end, ScrapedAction.IGNORE, "image")
            )
            return " " * (end - start)

        return pattern.sub(replace, text)

    def _scrape_link_urls(self, text: str, result: ScrapedDocument) -> str:
        """Blank URLs in [text](url) links, keeping the link text."""
        pattern = re.compile(r"(\[[^\]]*\])\(([^)]*)\)")

        def replace(match: re.Match) -> str:
            full_start, full_end = match.span()
            # Group 2 is the URL part (including parens)
            url_start = match.start(2) - 1  # Include opening paren
            url_end = match.end(2) + 1  # Include closing paren
            result.ranges.append(
                ScrapedRange(url_start, url_end, ScrapedAction.IGNORE, "link_url")
            )
            # Replace only the URL part with spaces
            return (
                match.group(1)
                + " " * (url_end - url_start)
            )

        return pattern.sub(replace, text)

    def _scrape_reference_definitions(
        self, text: str, result: ScrapedDocument
    ) -> str:
        """Blank reference-style link definitions [ref]: url."""
        pattern = re.compile(r"^ {0,3}\[[^\]]+\]:.*$", re.MULTILINE)

        def replace(match: re.Match) -> str:
            start, end = match.span()
            result.ranges.append(
                ScrapedRange(start, end, ScrapedAction.IGNORE, "link_reference_def")
            )
            return " " * (end - start)

        return pattern.sub(replace, text)

    def _scrape_html_tags(self, text: str, result: ScrapedDocument) -> str:
        """Blank HTML tags, keeping content between them."""
        pattern = re.compile(r"</?[a-zA-Z][^>]*>")

        def replace(match: re.Match) -> str:
            start, end = match.span()
            result.ranges.append(
                ScrapedRange(start, end, ScrapedAction.IGNORE, "html_tag")
            )
            return " " * (end - start)

        return pattern.sub(replace, text)

    def _scrape_html_comments(self, text: str, result: ScrapedDocument) -> str:
        """Blank HTML comments <!-- ... -->."""
        pattern = re.compile(r"<!--.*?-->", re.DOTALL)

        def replace(match: re.Match) -> str:
            start, end = match.span()
            result.ranges.append(
                ScrapedRange(start, end, ScrapedAction.IGNORE, "html_comment")
            )
            return " " * (end - start)

        return pattern.sub(replace, text)
