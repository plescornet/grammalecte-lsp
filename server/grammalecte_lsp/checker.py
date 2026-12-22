"""Grammalecte native API wrapper for LSP usage.

Provides a thin async-friendly wrapper around Grammalecte's GrammarChecker,
handling installation detection, options management, and error formatting.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from urllib.request import urlretrieve

logger = logging.getLogger(__name__)

GRAMMALECTE_VERSION = "2.3.0"
GRAMMALECTE_DOWNLOAD_URL = f"https://grammalecte.net/zip/Grammalecte-fr-v{GRAMMALECTE_VERSION}.zip"


@dataclass
class GrammalecteError:
    """A single error returned by Grammalecte."""

    start: int  # offset in the checked text (0-based)
    end: int  # offset in the checked text (0-based, exclusive)
    message: str
    rule_id: str = ""
    error_type: str = ""  # grammar option name or "spelling"
    suggestions: list[str] = field(default_factory=list)
    url: str = ""
    color: Optional[list[int]] = None

    @property
    def is_spelling(self) -> bool:
        return self.error_type == "spelling"


class GrammalecteNotInstalledError(RuntimeError):
    """Raised when Grammalecte is not installed and auto-install fails."""


class GrammalecteChecker:
    """Wrapper around Grammalecte's native Python API.

    Usage:
        checker = GrammalecteChecker()
        checker.ensure_installed()
        errors = checker.check_text("Je veut du fromage.")
    """

    def __init__(self, lang: str = "fr") -> None:
        self._lang = lang
        self._gc = None  # GrammarChecker instance (lazy)
        self._options: dict[str, bool] = {
            "html": True,
            "latex": True,
            "apos": False,
        }
        self._disabled_rules: set[str] = set()
        self._custom_dictionary: set[str] = set()

    @property
    def is_available(self) -> bool:
        """Check if Grammalecte can be imported."""
        try:
            import grammalecte  # noqa: F401

            return True
        except ImportError:
            return False

    def ensure_installed(self) -> bool:
        """Ensure Grammalecte is installed. Attempt auto-install if missing.

        Returns True if Grammalecte is available after this call.
        """
        if self.is_available:
            return True

        logger.info("Grammalecte not found, attempting auto-install...")
        try:
            self._install_grammalecte()
            return self.is_available
        except Exception as e:
            logger.error(f"Failed to auto-install Grammalecte: {e}")
            return False

    def _install_grammalecte(self) -> None:
        """Download and install Grammalecte from grammalecte.net."""
        with tempfile.TemporaryDirectory(prefix="grammalecte_install_") as tmpdir:
            tmp_path = Path(tmpdir)
            zip_path = tmp_path / f"Grammalecte-fr-v{GRAMMALECTE_VERSION}.zip"

            logger.info(f"Downloading Grammalecte v{GRAMMALECTE_VERSION}...")
            urlretrieve(GRAMMALECTE_DOWNLOAD_URL, zip_path)

            extract_dir = tmp_path / "extracted"
            extract_dir.mkdir()
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(extract_dir)

            # Find the directory containing setup.py (may be at root or one level deep)
            setup_dir = None
            if (extract_dir / "setup.py").exists():
                setup_dir = extract_dir
            else:
                for item in extract_dir.iterdir():
                    if item.is_dir() and (item / "setup.py").exists():
                        setup_dir = item
                        break

            if not setup_dir:
                raise GrammalecteNotInstalledError(
                    "Could not find setup.py in downloaded archive"
                )

            logger.info(f"Installing Grammalecte from {setup_dir}...")
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", str(setup_dir)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    def _get_checker(self):
        """Lazy-load the GrammarChecker instance."""
        if self._gc is None:
            import grammalecte

            self._gc = grammalecte.GrammarChecker(self._lang)
            self._gc.gce.setOptions(self._options)
            for rule_id in self._disabled_rules:
                self._gc.gce.ignoreRule(rule_id)
        return self._gc

    def set_option(self, name: str, value: bool) -> None:
        """Set a Grammalecte option (e.g. 'html', 'latex', 'apos', 'typo'...)."""
        self._options[name] = value
        if self._gc is not None:
            self._gc.gce.setOptions({name: value})

    def set_options(self, options: dict[str, bool]) -> None:
        """Set multiple Grammalecte options at once."""
        self._options.update(options)
        if self._gc is not None:
            self._gc.gce.setOptions(options)

    def disable_rule(self, rule_id: str) -> None:
        """Disable a specific grammar rule by its ID."""
        self._disabled_rules.add(rule_id)
        if self._gc is not None:
            self._gc.gce.ignoreRule(rule_id)

    def enable_rule(self, rule_id: str) -> None:
        """Re-enable a previously disabled rule."""
        self._disabled_rules.discard(rule_id)
        if self._gc is not None:
            self._gc.gce.reactivateRule(rule_id)

    def add_to_dictionary(self, word: str) -> None:
        """Add a word to the custom dictionary (filtered at LSP level)."""
        self._custom_dictionary.add(word.lower())

    def check_text(self, text: str) -> list[GrammalecteError]:
        """Check a text and return a list of errors.

        Args:
            text: The text to check (single paragraph or multi-line).

        Returns:
            List of GrammalecteError with offsets relative to the input text.
        """
        gc = self._get_checker()
        errors: list[GrammalecteError] = []

        # Process paragraph by paragraph to get accurate line offsets
        paragraphs = self._split_paragraphs(text)

        for para_start, para_text in paragraphs:
            grammar_errs, spell_errs = gc.getParagraphErrors(para_text)

            for err in grammar_errs:
                errors.append(
                    GrammalecteError(
                        start=para_start + err["nStart"],
                        end=para_start + err["nEnd"],
                        message=err.get("sMessage", ""),
                        rule_id=err.get("sRuleId", ""),
                        error_type=err.get("sType", "grammar"),
                        suggestions=err.get("aSuggestions", []),
                        url=err.get("URL", ""),
                        color=err.get("aColor"),
                    )
                )

            for err in spell_errs:
                word = err.get("sValue", "")
                # Skip words in custom dictionary
                if word.lower() in self._custom_dictionary:
                    continue
                errors.append(
                    GrammalecteError(
                        start=para_start + err["nStart"],
                        end=para_start + err["nEnd"],
                        message=f"Mot inconnu : {word}",
                        rule_id="spelling",
                        error_type="spelling",
                        suggestions=err.get("aSuggestions", []),
                    )
                )

        return errors

    @staticmethod
    def _split_paragraphs(text: str) -> list[tuple[int, str]]:
        """Split text into paragraphs, returning (start_offset, paragraph_text).

        A paragraph is a block of non-empty lines. Offsets are relative to
        the original text.
        """
        paragraphs: list[tuple[int, str]] = []
        lines = text.split("\n")
        current_start = 0
        current_lines: list[str] = []
        offset = 0

        for line in lines:
            if line.strip():
                if not current_lines:
                    current_start = offset
                current_lines.append(line)
            else:
                if current_lines:
                    paragraphs.append((current_start, "\n".join(current_lines)))
                    current_lines = []
            offset += len(line) + 1  # +1 for \n

        if current_lines:
            paragraphs.append((current_start, "\n".join(current_lines)))

        return paragraphs
