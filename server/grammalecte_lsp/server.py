"""Grammalecte LSP server.

A Language Server Protocol implementation that provides French grammar
and spelling checking via Grammalecte, with markup scraping for
Markdown and plain text documents.
"""

from __future__ import annotations

import logging
import os
import sys
import threading
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlparse

from lsprotocol.types import (
    CodeAction,
    CodeActionKind,
    CodeActionParams,
    Command,
    Diagnostic,
    DiagnosticSeverity,
    DidChangeTextDocumentParams,
    DidCloseTextDocumentParams,
    DidOpenTextDocumentParams,
    Position,
    PublishDiagnosticsParams,
    Range,
    TextEdit,
    WorkspaceEdit,
)
from pygls.lsp.server import LanguageServer

from .checker import GrammalecteChecker, GrammalecteError
from .scraping import LatexScraper, MarkdownScraper, PlainTextScraper, ScrapedDocument

logger = logging.getLogger("grammalecte-lsp")

# Language ID → scraper class mapping
SCRAPERS = {
    "plaintext": PlainTextScraper,
    "text": PlainTextScraper,
    "txt": PlainTextScraper,
    "markdown": MarkdownScraper,
    "md": MarkdownScraper,
    "latex": LatexScraper,
    "tex": LatexScraper,
}


class GrammalecteLanguageServer(LanguageServer):
    """LSP server for Grammalecte grammar checking."""

    def __init__(self) -> None:
        super().__init__("grammalecte-lsp", "0.3.3")
        self.checker = GrammalecteChecker()
        self._scrapers: dict[str, PlainTextScraper | MarkdownScraper | LatexScraper] = {}
        self._debounce_timers: dict[str, threading.Timer] = {}
        self._debounce_seconds = 0.5
        self._config: dict = {
            "enabled": True,
            "language": "fr",
            "options": {
                "html": True,
                "latex": True,
                "apos": False,
            },
            "disabledRules": [],
            "dictionary": [],
            "latexCommands": {},
            "latexEnvironments": {},
            # Rules disabled by default for LaTeX documents (handled by babel
            # in the rendered output). Can be overridden via settings.
            "latexDisabledRules": [
                "nbsp_avant_double_ponctuation",
                "nbsp_ajout_avant_double_ponctuation",
                "nbsp_avant_deux_points",
                "nbsp_ajout_avant_deux_points",
                "unit_nbsp_avant_unités1",
                "unit_nbsp_avant_unités3",
            ],
            "externalFiles": {
                "dictionary": [],
                "disabledRules": [],
                "latexCommands": [],
                "latexEnvironments": [],
            },
        }
        # Default external file paths (ltex-ls-plus pattern).
        # Can be overridden via settings.json.
        self._default_external_files = {
            "dictionary": [os.path.expanduser("~/.config/grammalecte/dictionary.txt")],
            "disabledRules": [os.path.expanduser("~/.config/grammalecte/disabled_rules.txt")],
            "latexCommands": [os.path.expanduser("~/.config/grammalecte/latex_commands.txt")],
            "latexEnvironments": [os.path.expanduser("~/.config/grammalecte/latex_environments.txt")],
        }

    def _get_external_files(self, key: str) -> list[str]:
        """Get external file paths for a config key, with defaults.

        Returns the user-configured paths if any, otherwise the defaults.
        Following the ltex-ls-plus pattern.
        """
        configured = self._config.get("externalFiles", {}).get(key, [])
        if configured:
            return [os.path.expanduser(p) for p in configured]
        return self._default_external_files.get(key, [])

    def _load_external_files(self) -> None:
        """Load dictionary words and disabled rules from external files.

        Called on startup and when configuration changes. Files are simple
        text files with one entry per line (ltex-ls-plus format).
        Lines starting with # are comments.
        """
        # Load dictionary
        for path in self._get_external_files("dictionary"):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        word = line.strip()
                        if word and not word.startswith("#"):
                            self.checker.add_to_dictionary(word)
                            if word not in self._config["dictionary"]:
                                self._config["dictionary"].append(word)
                logger.info(f"Loaded dictionary from {path}")
            except FileNotFoundError:
                pass  # File doesn't exist yet, will be created on first write
            except Exception as e:
                logger.warning(f"Failed to load dictionary from {path}: {e}")

        # Load disabled rules
        for path in self._get_external_files("disabledRules"):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        rule_id = line.strip()
                        if rule_id and not rule_id.startswith("#"):
                            self.checker.disable_rule(rule_id)
                            if rule_id not in self._config["disabledRules"]:
                                self._config["disabledRules"].append(rule_id)
                logger.info(f"Loaded disabled rules from {path}")
            except FileNotFoundError:
                pass
            except Exception as e:
                logger.warning(f"Failed to load disabled rules from {path}: {e}")

        # Load LaTeX command overrides: format "prototype=action" per line
        for path in self._get_external_files("latexCommands"):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#"):
                            continue
                        if "=" in line:
                            prototype, _, action = line.partition("=")
                            prototype = prototype.strip()
                            action = action.strip()
                            if prototype and action:
                                self._config["latexCommands"][prototype] = action
                logger.info(f"Loaded LaTeX commands from {path}")
            except FileNotFoundError:
                pass
            except Exception as e:
                logger.warning(f"Failed to load LaTeX commands from {path}: {e}")

        # Load LaTeX environment overrides: format "env_name=action" per line
        for path in self._get_external_files("latexEnvironments"):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#"):
                            continue
                        if "=" in line:
                            name, _, action = line.partition("=")
                            name = name.strip()
                            action = action.strip()
                            if name and action:
                                self._config["latexEnvironments"][name] = action
                logger.info(f"Loaded LaTeX environments from {path}")
            except FileNotFoundError:
                pass
            except Exception as e:
                logger.warning(f"Failed to load LaTeX environments from {path}: {e}")

        # Invalidate scraper cache so LaTeX scrapers are rebuilt with new config
        self._scrapers.clear()

    def _append_to_external_file(self, key: str, entry: str) -> bool:
        """Append an entry to the first configured external file.

        Following the ltex-ls-plus pattern: the server writes to the first
        file listed for the key. Creates the file and parent directories
        if they don't exist.

        Returns True if the write succeeded.
        """
        paths = self._get_external_files(key)
        if not paths:
            logger.warning(f"No external file configured for {key}")
            return False

        path = paths[0]
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            # Check if entry already exists
            existing = set()
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    existing = {line.strip() for line in f if line.strip()}
            if entry in existing:
                return True  # Already there

            with open(path, "a", encoding="utf-8") as f:
                f.write(entry + "\n")
            logger.info(f"Appended '{entry}' to {path}")
            return True
        except Exception as e:
            logger.error(f"Failed to write to {path}: {e}")
            return False

    def _upsert_external_file_entry(self, key: str, entry: str) -> bool:
        """Insert or replace a 'field=value' entry in the first external file.

        Used for LaTeX command/environment overrides: re-applying an action
        on the same command replaces the existing line instead of
        duplicating it. Comments and other lines are preserved.
        """
        paths = self._get_external_files(key)
        if not paths:
            logger.warning(f"No external file configured for {key}")
            return False

        path = paths[0]
        field = entry.partition("=")[0].strip()
        try:
            dirpath = os.path.dirname(path)
            if dirpath:
                os.makedirs(dirpath, exist_ok=True)
            lines: list[str] = []
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    lines = f.read().splitlines()
            for idx, line in enumerate(lines):
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                if stripped.partition("=")[0].strip() == field:
                    lines[idx] = entry
                    break
            else:
                lines.append(entry)
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            logger.info(f"Upserted '{entry}' in {path}")
            return True
        except Exception as e:
            logger.error(f"Failed to write to {path}: {e}")
            return False

    def _recheck_open_documents(self) -> None:
        """Re-check all open documents (after a configuration change)."""
        for uri, doc in self.workspace.text_documents.items():
            self._check_document(uri, doc.source, doc.language_id)

    def set_latex_command(self, prototype: str, action: str) -> None:
        """Persist a LaTeX command action override and re-check open documents."""
        action = action.strip().lower()
        if action not in ("ignore", "dummy", "default"):
            logger.warning(f"Unknown LaTeX action '{action}', using 'default'")
            action = "default"
        self._upsert_external_file_entry("latexCommands", f"{prototype}={action}")
        self._config.setdefault("latexCommands", {})[prototype] = action
        self._scrapers.clear()
        logger.info(f"LaTeX command '{prototype}' -> {action}")
        self._recheck_open_documents()

    def set_latex_environment(self, name: str, action: str) -> None:
        """Persist a LaTeX environment action override and re-check documents."""
        action = action.strip().lower()
        if action not in ("ignore", "dummy", "default"):
            logger.warning(f"Unknown LaTeX action '{action}', using 'default'")
            action = "default"
        self._upsert_external_file_entry("latexEnvironments", f"{name}={action}")
        self._config.setdefault("latexEnvironments", {})[name] = action
        self._scrapers.clear()
        logger.info(f"LaTeX environment '{name}' -> {action}")
        self._recheck_open_documents()

    def _get_scraper(self, language_id: str):
        """Get or create a scraper for the given language ID."""
        lang = language_id.lower()
        if lang not in self._scrapers:
            scraper_cls = SCRAPERS.get(lang, PlainTextScraper)
            doc_language = self._config.get("language", "fr")
            if scraper_cls is LatexScraper:
                latex_config = {
                    "latexCommands": self._config.get("latexCommands", {}),
                    "latexEnvironments": self._config.get("latexEnvironments", {}),
                }
                self._scrapers[lang] = scraper_cls(config=latex_config, language=doc_language)
            else:
                self._scrapers[lang] = scraper_cls(language=doc_language)
        return self._scrapers[lang]

    def _offset_to_position(self, text: str, offset: int) -> Position:
        """Convert a character offset to an LSP Position (line, character)."""
        line = 0
        line_start = 0
        for i, char in enumerate(text):
            if i >= offset:
                break
            if char == "\n":
                line += 1
                line_start = i + 1
        return Position(line=line, character=offset - line_start)

    def _errors_to_diagnostics(
        self, text: str, errors: list[GrammalecteError], scraped: ScrapedDocument,
        filter_scraped: bool = True,
    ) -> list[Diagnostic]:
        """Convert Grammalecte errors to LSP diagnostics.

        Args:
            filter_scraped: If True, skip errors overlapping scraped ranges
                (blanking artifacts). Set to False for cell segment diagnostics
                which legitimately overlap the table_row IGNORE range.
        """
        diagnostics = []
        for error in errors:
            # Skip errors that overlap with scraped ranges (blanking artifacts)
            if filter_scraped and scraped.overlaps_scraped(error.start, error.end):
                continue

            start_pos = self._offset_to_position(text, error.start)
            end_pos = self._offset_to_position(text, error.end)

            severity = (
                DiagnosticSeverity.Warning
                if error.is_spelling
                else DiagnosticSeverity.Information
            )

            # Build a rich message
            message = error.message
            if error.suggestions:
                message += f" — Suggestions : {', '.join(error.suggestions[:5])}"
            if error.rule_id and error.rule_id != "spelling":
                message += f" [{error.rule_id}]"

            # Store structured data for code actions
            data = {
                "suggestions": error.suggestions,
                "rule_id": error.rule_id,
                "error_type": error.error_type,
            }

            diagnostic = Diagnostic(
                range=Range(start=start_pos, end=end_pos),
                message=message,
                severity=severity,
                source="grammalecte",
                code=error.rule_id or error.error_type,
                data=data,
            )
            diagnostics.append(diagnostic)

        return diagnostics

    def _publish(self, uri: str, diagnostics: list[Diagnostic]) -> None:
        """Publish diagnostics to the client."""
        self.text_document_publish_diagnostics(
            PublishDiagnosticsParams(uri=uri, diagnostics=diagnostics)
        )

    def _check_document(self, uri: str, text: str, language_id: str) -> None:
        """Check a document and publish diagnostics."""
        if not self._config.get("enabled", True):
            self._publish(uri, [])
            return

        if not self.checker.is_available:
            if not self.checker.ensure_installed():
                logger.error("Grammalecte is not available, skipping check")
                return

        scraper = self._get_scraper(language_id)
        scraped = scraper.scrape(text)

        errors = self.checker.check_text(scraped.scraped_text)

        # Filter LaTeX-specific default disabled rules (e.g. nbsp handled by babel)
        lang = language_id.lower()
        if lang in ("latex", "tex"):
            latex_disabled = set(self._config.get("latexDisabledRules", []))
            if latex_disabled:
                errors = [e for e in errors if e.rule_id not in latex_disabled]

        diagnostics = self._errors_to_diagnostics(text, errors, scraped)

        # Check table cell segments independently.
        # Each cell is checked as its own text so that adjacent cells'
        # content doesn't interfere with grammar analysis.
        for segment in scraped.cell_segments:
            cell_errors = self.checker.check_text(segment.text)
            for error in cell_errors:
                # Map cell-relative offsets to original document offsets
                mapped_error = GrammalecteError(
                    start=segment.original_start + error.start,
                    end=segment.original_start + error.end,
                    message=error.message,
                    rule_id=error.rule_id,
                    error_type=error.error_type,
                    suggestions=error.suggestions,
                    url=error.url,
                    color=error.color,
                )
                # filter_scraped=False: cell diagnostics legitimately overlap
                # the table_row IGNORE range (the line is blanked in the main
                # text flow but cell content is checked independently).
                diagnostics.extend(
                    self._errors_to_diagnostics(
                        text, [mapped_error], scraped, filter_scraped=False
                    )
                )

        logger.info(
            f"Checked {uri}: {len(diagnostics)} diagnostics "
            f"({len(scraped.ranges)} scraped ranges, "
            f"{len(scraped.cell_segments)} cell segments)"
        )
        self._publish(uri, diagnostics)


server = GrammalecteLanguageServer()


@server.feature("initialize")
def initialize(params) -> None:
    """Handle initialization — apply initial configuration from initializationOptions."""
    opts = getattr(params, "initialization_options", None)
    if isinstance(opts, dict):
        grammalecte_settings = opts.get("grammalecte", opts)
        server._config.update(grammalecte_settings)

        if "options" in grammalecte_settings:
            server.checker.set_options(grammalecte_settings["options"])
        if "disabledRules" in grammalecte_settings:
            for rule_id in grammalecte_settings["disabledRules"]:
                server.checker.disable_rule(rule_id)
        if "dictionary" in grammalecte_settings:
            for word in grammalecte_settings["dictionary"]:
                server.checker.add_to_dictionary(word)

        logger.info(f"Initial configuration: {server._config}")

    # Load external files (dictionary, disabled rules) — ltex-ls-plus pattern
    server._load_external_files()


@server.feature("textDocument/didOpen")
def did_open(params: DidOpenTextDocumentParams) -> None:
    """Handle document open."""
    doc = params.text_document
    logger.info(f"Document opened: {doc.uri} (language: {doc.language_id})")
    server._check_document(doc.uri, doc.text, doc.language_id)


@server.feature("textDocument/didChange")
def did_change(params: DidChangeTextDocumentParams) -> None:
    """Handle document change with debouncing.

    Uses the workspace document source (always full text, updated by pygls
    before this handler is called) rather than content_changes which only
    contains deltas in incremental sync mode.

    Debounced: waits for the user to stop typing before re-checking, to
    avoid running Grammalecte on every keystroke.
    """
    doc_uri = params.text_document.uri

    # Cancel any pending check for this document
    if doc_uri in server._debounce_timers:
        server._debounce_timers[doc_uri].cancel()

    def check():
        doc = server.workspace.get_text_document(doc_uri)
        if doc is None:
            return
        server._check_document(doc_uri, doc.source, doc.language_id)
        server._debounce_timers.pop(doc_uri, None)

    timer = threading.Timer(server._debounce_seconds, check)
    timer.daemon = True
    server._debounce_timers[doc_uri] = timer
    timer.start()


@server.feature("textDocument/didClose")
def did_close(params: DidCloseTextDocumentParams) -> None:
    """Clear diagnostics when a document is closed."""
    uri = params.text_document.uri
    if uri in server._debounce_timers:
        server._debounce_timers[uri].cancel()
        server._debounce_timers.pop(uri, None)
    server._publish(uri, [])


@server.feature("workspace/didChangeConfiguration")
def did_change_configuration(params) -> None:
    """Handle configuration changes from the client."""
    settings = params.settings
    if isinstance(settings, dict):
        grammalecte_settings = settings.get("grammalecte", settings)
        server._config.update(grammalecte_settings)

        if "options" in grammalecte_settings:
            server.checker.set_options(grammalecte_settings["options"])
        if "disabledRules" in grammalecte_settings:
            for rule_id in grammalecte_settings["disabledRules"]:
                server.checker.disable_rule(rule_id)
        if "dictionary" in grammalecte_settings:
            for word in grammalecte_settings["dictionary"]:
                server.checker.add_to_dictionary(word)

        logger.info(f"Configuration updated: {server._config}")

        # Reload external files in case paths changed
        server._load_external_files()

        # Invalidate scraper cache if LaTeX config changed
        if "latexCommands" in grammalecte_settings or "latexEnvironments" in grammalecte_settings:
            server._scrapers.clear()

        # Re-check all open documents with the new configuration
        for uri, doc in server.workspace.text_documents.items():
            server._check_document(uri, doc.source, doc.language_id)


def _is_dictionary_word(word: str) -> bool:
    """Check if a word can be added to the custom dictionary.

    Allows letters, digits, apostrophes and hyphens (e.g. "MP2I",
    "aujourd'hui", "arc-en-ciel") — but not multi-word spans or
    punctuation-only ranges.
    """
    return (
        bool(word)
        and any(c.isalpha() for c in word)
        and all(c.isalnum() or c in "'’-" for c in word)
    )


@server.feature("textDocument/codeAction")
def code_action(params: CodeActionParams) -> list[CodeAction]:
    """Provide quick fixes from Grammalecte suggestions.

    For each diagnostic in the requested range that has suggestions,
    create a CodeAction for each suggestion. Also offers 'add to dictionary'
    for spelling errors.
    """
    actions: list[CodeAction] = []
    doc_uri = params.text_document.uri

    for diagnostic in params.context.diagnostics:
        if diagnostic.source != "grammalecte":
            continue

        data = diagnostic.data or {}
        suggestions = data.get("suggestions", [])
        rule_id = data.get("rule_id", "")
        error_type = data.get("error_type", "")

        # Quick fixes: apply each suggestion
        for suggestion in suggestions:
            # Clean up the suggestion text
            replacement = suggestion.strip()
            if not replacement:
                continue

            edit = TextEdit(range=diagnostic.range, new_text=replacement)
            action = CodeAction(
                title=f"Remplacer par « {replacement} »",
                kind=CodeActionKind.QuickFix,
                diagnostics=[diagnostic],
                edit=WorkspaceEdit(
                    changes={doc_uri: [edit]}
                ),
            )
            actions.append(action)

        # Add to dictionary for spelling errors
        if error_type == "spelling" or rule_id == "spelling":
            # Extract the misspelled word from the diagnostic range
            doc = server.workspace.get_text_document(doc_uri)
            if doc:
                start_offset = doc.offset_at_position(diagnostic.range.start)
                end_offset = doc.offset_at_position(diagnostic.range.end)
                word = doc.source[start_offset:end_offset]
                if _is_dictionary_word(word):
                    action = CodeAction(
                        title=f"Ajouter « {word} » au dictionnaire",
                        kind=CodeActionKind.QuickFix,
                        diagnostics=[diagnostic],
                        command=Command(
                            title=f"Ajouter « {word} » au dictionnaire",
                            command="grammalecte.addToDictionary",
                            arguments=[word],
                        ),
                    )
                    actions.append(action)

        # Disable rule action
        if rule_id and rule_id != "spelling":
            action = CodeAction(
                title=f"Désactiver la règle « {rule_id} »",
                kind=CodeActionKind.QuickFix,
                diagnostics=[diagnostic],
                command=Command(
                    title=f"Désactiver la règle « {rule_id} »",
                    command="grammalecte.disableRule",
                    arguments=[rule_id],
                ),
            )
            actions.append(action)

        # LaTeX quick fixes: act on the enclosing command or environment
        doc = server.workspace.get_text_document(doc_uri)
        if doc is not None and doc.language_id.lower() in ("latex", "tex"):
            scraper = server._get_scraper(doc.language_id)
            if isinstance(scraper, LatexScraper):
                offset = doc.offset_at_position(diagnostic.range.start)
                context = scraper.find_context(doc.source, offset)
                if context.command_prototype:
                    display = f"\\{context.command_name}" if context.command_name else context.command_prototype
                    actions.append(CodeAction(
                        title=f"Ignorer la commande « {display} »",
                        kind=CodeActionKind.QuickFix,
                        diagnostics=[diagnostic],
                        command=Command(
                            title=f"Ignorer la commande « {display} »",
                            command="grammalecte.setLatexCommand",
                            arguments=[context.command_prototype, "ignore"],
                        ),
                    ))
                    actions.append(CodeAction(
                        title=f"Remplacer la commande « {display} » par un dummy",
                        kind=CodeActionKind.QuickFix,
                        diagnostics=[diagnostic],
                        command=Command(
                            title=f"Remplacer la commande « {display} » par un dummy",
                            command="grammalecte.setLatexCommand",
                            arguments=[context.command_prototype, "dummy"],
                        ),
                    ))
                if context.environment:
                    actions.append(CodeAction(
                        title=f"Ignorer l'environnement « {context.environment} »",
                        kind=CodeActionKind.QuickFix,
                        diagnostics=[diagnostic],
                        command=Command(
                            title=f"Ignorer l'environnement « {context.environment} »",
                            command="grammalecte.setLatexEnvironment",
                            arguments=[context.environment, "ignore"],
                        ),
                    ))

    return actions


@server.command("grammalecte.addToDictionary")
def cmd_add_to_dictionary(word: str) -> None:
    """Add a word to the custom dictionary and persist to external file."""
    server._append_to_external_file("dictionary", word)
    server.checker.add_to_dictionary(word)
    if word not in server._config["dictionary"]:
        server._config["dictionary"].append(word)
    logger.info(f"Added '{word}' to dictionary")
    for uri, doc in server.workspace.text_documents.items():
        server._check_document(uri, doc.source, doc.language_id)


@server.command("grammalecte.disableRule")
def cmd_disable_rule(rule_id: str) -> None:
    """Disable a grammar rule and persist to external file."""
    server._append_to_external_file("disabledRules", rule_id)
    server.checker.disable_rule(rule_id)
    if rule_id not in server._config["disabledRules"]:
        server._config["disabledRules"].append(rule_id)
    logger.info(f"Disabled rule '{rule_id}'")
    for uri, doc in server.workspace.text_documents.items():
        server._check_document(uri, doc.source, doc.language_id)


@server.command("grammalecte.setLatexCommand")
def cmd_set_latex_command(prototype: str, action: str) -> None:
    """Persist a LaTeX command action (ignore/dummy/default) and re-check."""
    server.set_latex_command(prototype, action)


@server.command("grammalecte.setLatexEnvironment")
def cmd_set_latex_environment(name: str, action: str) -> None:
    """Persist a LaTeX environment action (ignore/default) and re-check."""
    server.set_latex_environment(name, action)


def main() -> None:
    """Entry point for the LSP server."""
    import argparse

    from . import __version__

    parser = argparse.ArgumentParser(
        prog="grammalecte-lsp",
        description="LSP server for French grammar and spelling checking with Grammalecte.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--check",
        metavar="FILE",
        help="Check a file and print diagnostics to stdout (non-LSP mode, for testing).",
    )
    args = parser.parse_args()

    if args.check:
        _cli_check(args.check)
        return

    # Configure logging only for LSP mode (keep stdout clean for CLI commands)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stderr,
    )

    logger.info("Starting Grammalecte LSP server...")
    server.start_io()


def _detect_language_id(path: Path) -> str:
    """Detect the language id from a file path (CLI mode)."""
    suffix = path.suffix.lower()
    if suffix in (".md", ".markdown"):
        return "markdown"
    if suffix in (".tex", ".latex"):
        return "latex"
    return "plaintext"


def _cli_check(filepath: str) -> None:
    """Check a file outside LSP mode — useful for testing and debugging."""
    import json

    path = Path(filepath)
    if not path.exists():
        print(f"Error: file not found: {filepath}", file=sys.stderr)
        sys.exit(1)

    text = path.read_text(encoding="utf-8")
    language_id = _detect_language_id(path)

    # Load persistent configuration (dictionary, disabled rules, LaTeX
    # overrides) so CLI output matches LSP behavior.
    server._load_external_files()

    if not server.checker.is_available and not server.checker.ensure_installed():
        print("Error: Grammalecte is not available", file=sys.stderr)
        sys.exit(1)

    scraper = server._get_scraper(language_id)
    scraped = scraper.scrape(text)

    all_errors = server.checker.check_text(scraped.scraped_text)

    # Filter LaTeX-specific disabled rules, like the LSP path does
    if language_id in ("latex", "tex"):
        latex_disabled = set(server._config.get("latexDisabledRules", []))
        if latex_disabled:
            all_errors = [e for e in all_errors if e.rule_id not in latex_disabled]

    diagnostics = server._errors_to_diagnostics(text, all_errors, scraped)

    # Also check cell segments
    for segment in scraped.cell_segments:
        cell_errors = server.checker.check_text(segment.text)
        for error in cell_errors:
            mapped = GrammalecteError(
                start=segment.original_start + error.start,
                end=segment.original_start + error.end,
                message=error.message,
                rule_id=error.rule_id,
                error_type=error.error_type,
                suggestions=error.suggestions,
                url=error.url,
                color=error.color,
            )
            diagnostics.extend(
                server._errors_to_diagnostics(text, [mapped], scraped, filter_scraped=False)
            )

    result = {
        "file": filepath,
        "language": language_id,
        "diagnostics": [
            {
                "line": d.range.start.line + 1,
                "column": d.range.start.character + 1,
                "end_line": d.range.end.line + 1,
                "end_column": d.range.end.character + 1,
                "code": d.code,
                "severity": str(d.severity),
                "message": d.message,
            }
            for d in diagnostics
        ],
        "count": len(diagnostics),
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
