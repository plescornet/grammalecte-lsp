"""LaTeX scraper: handles commands, environments, math, comments.

Uses the same default command/environment signatures as ltex-ls
(642 commands, 11 environments). Offset-preserving: scraped text has
the same length as the original.

Action semantics (from ltex-ls):
- Ignore: blank command + arguments entirely (spaces)
- Dummy: replace command + arguments with a dummy word (Jimmy-N)
- Default (unknown commands/environments): blank command name + braces,
  keep argument content as text to check

Processing approach: character-by-character scanner (like ltex-ls),
not regex-based. This handles nesting and context correctly.
"""

from __future__ import annotations

import re
from typing import Optional

from .base import (
    BaseScraper,
    ScrapedAction,
    ScrapedDocument,
    ScrapedRange,
)
from .latex_defaults import DEFAULT_COMMANDS, DEFAULT_ENVIRONMENTS

# Math environments from ltex-ls (exact list)
MATH_ENVIRONMENTS = {
    "align", "align*", "alignat", "alignat*", "displaymath",
    "eqnarray", "eqnarray*", "equation", "equation*", "flalign",
    "flalign*", "formula", "gather", "gather*", "math", "multline",
    "multline*",
}

# Verbatim-like environments (always ignored)
VERBATIM_ENVIRONMENTS = {
    "verbatim", "verbatim*", "lstlisting", "minted", "Verbatim",
    "BVerbatim", "LVerbatim", "SaveVerbatim", "VerbatimOut",
    "listing", "alltt", "comment",
}


def _parse_prototype(prototype: str) -> tuple[str, list[str]]:
    """Parse a prototype like '\\cite[]{}' into (command_name, [arg_types]).

    The prototype string in Python source has escaped backslashes:
    "\\\\cite[]{}" represents the actual string "\\cite[]{}" (1 backslash).
    """
    s = prototype
    # Remove leading backslash (could be 1 or 2 chars in the raw string)
    if s.startswith("\\"):
        s = s[1:]

    # Extract command name (letters and @)
    match = re.match(r"^([a-zA-Z@]+)", s)
    if not match:
        return s, []

    name = match.group(1)
    rest = s[match.end():]

    # Parse argument types and star
    arg_types = []
    i = 0
    while i < len(rest):
        if rest[i] == "*":
            i += 1
        elif rest[i:i+2] == "{}":
            arg_types.append("Brace")
            i += 2
        elif rest[i:i+2] == "[]":
            arg_types.append("Bracket")
            i += 2
        elif rest[i:i+2] == "()":
            arg_types.append("Parenthesis")
            i += 2
        else:
            i += 1

    return name, arg_types


def _normalize_action(action: str) -> str:
    """Normalize action string to canonical form (Ignore/Dummy/Default)."""
    a = action.strip().lower()
    if a == "ignore":
        return "Ignore"
    if a == "dummy":
        return "Dummy"
    return "Default"


def _build_command_map(
    user_commands: Optional[dict[str, str]] = None,
) -> dict[str, list[tuple[list[str], str, bool, bool, bool]]]:
    """Build lookup: command_name -> [(arg_types, action, plural, vowel, has_star), ...].

    Starts from ltex-ls defaults, then applies user overrides.
    User entries replace defaults with the same (name, arg_types, has_star) signature.
    Sorted by (has_star desc, arg_count desc) so most specific first.
    """
    # Use a dict keyed by (name, arg_types_tuple, has_star) for dedup/override
    entries: dict[tuple[str, tuple[str, ...], bool], tuple[list[str], str, bool, bool, bool]] = {}

    for prototype, action, plural, vowel in DEFAULT_COMMANDS:
        name, arg_types = _parse_prototype(prototype)
        if not name:
            continue
        has_star = "*" in prototype.split(name, 1)[-1] if name in prototype else False
        key = (name, tuple(arg_types), has_star)
        entries[key] = (arg_types, action, plural, vowel, has_star)

    # Apply user overrides
    if user_commands:
        for prototype, action in user_commands.items():
            name, arg_types = _parse_prototype(prototype)
            if not name:
                continue
            has_star = "*" in prototype.split(name, 1)[-1] if name in prototype else False
            key = (name, tuple(arg_types), has_star)
            entries[key] = (arg_types, _normalize_action(action), False, False, has_star)

    # Convert to command_map format
    command_map: dict[str, list[tuple[list[str], str, bool, bool, bool]]] = {}
    for (name, _, _), entry in entries.items():
        if name not in command_map:
            command_map[name] = []
        command_map[name].append(entry)

    # Sort by (has_star desc, arg_count desc) so most specific first
    for name in command_map:
        command_map[name].sort(
            key=lambda x: (x[4], len(x[0])), reverse=True
        )

    return command_map


def _build_env_actions(
    user_environments: Optional[dict[str, str]] = None,
) -> dict[str, str]:
    """Build environment name -> action map from defaults + user overrides."""
    env_actions: dict[str, str] = {}

    for name, action in DEFAULT_ENVIRONMENTS:
        clean = name
        if clean.startswith("\\begin{"):
            clean = clean[7:]
        if clean.endswith("}"):
            clean = clean[:-1]
        if clean.endswith("[]"):
            clean = clean[:-2]
        env_actions[clean] = action

    # Apply user overrides
    if user_environments:
        for name, action in user_environments.items():
            env_actions[name] = _normalize_action(action)

    return env_actions


class LatexScraper(BaseScraper):
    """Scraper for LaTeX documents using a character-by-character scanner.

    Config options (passed via `config` dict):
    - `latexCommands`: dict of prototype -> action ("ignore"/"dummy"/"default")
      e.g. {"\\\\zcref{}": "dummy", "\\\\DPR{}": "ignore"}
    - `latexEnvironments`: dict of env_name -> action
      e.g. {"competences": "default", "exo": "ignore"}
    """

    def __init__(self, config: Optional[dict] = None, language: str = "fr") -> None:
        super().__init__(language=language)
        self.config = config or {}
        user_commands = self.config.get("latexCommands")
        user_environments = self.config.get("latexEnvironments")
        self._command_map = _build_command_map(user_commands)
        self._env_actions = _build_env_actions(user_environments)

    def scrape(self, text: str) -> ScrapedDocument:
        self.dummy_generator.reset()
        result = ScrapedDocument(original_text=text, scraped_text=text)
        scraped = self._scan(text, result)
        result.scraped_text = scraped
        return result

    def _scan(self, text: str, result: ScrapedDocument) -> str:
        """Main scanner: walks through the text character by character."""
        chars = list(text)
        n = len(chars)
        i = 0

        # Track mode stack for environments
        # Each entry: (mode, env_name, start_pos)
        # mode: 'ignore' (blank everything), 'text' (keep content)
        mode_stack: list[tuple[str, str, int]] = [("text", "", 0)]

        while i < n:
            c = chars[i]

            # Already blanked by a previous operation
            if c == " ":
                i += 1
                continue

            current_mode = mode_stack[-1][0]

            # In ignore mode, blank everything except \end{...}
            if current_mode == "ignore":
                # Check for \end{env_name} to exit ignore mode
                if c == "\\" and i + 1 < n and chars[i + 1] == "e":
                    end_match = self._match_end_environment(chars, i, n)
                    if end_match:
                        env_name, end_pos = end_match
                        expected_env = mode_stack[-1][1]
                        if env_name == expected_env:
                            # Blank the \end{...} marker
                            self._blank_range(chars, i, end_pos, result, "env_end")
                            mode_stack.pop()
                            i = end_pos
                            continue
                # Blank this character
                chars[i] = " "
                i += 1
                continue

            # --- Text mode processing ---

            # Comment: % to end of line
            if c == "%":
                end = i
                while end < n and chars[end] != "\n":
                    end += 1
                self._blank_range(chars, i, end, result, "comment")
                i = end
                continue

            # Escaped characters: \%, \$, \&, \{, \}, \_, \#, etc.
            if c == "\\" and i + 1 < n:
                next_c = chars[i + 1]
                # Escaped special chars — keep the char, blank the backslash
                if next_c in "%$&{}#_":
                    self._blank_range(chars, i, i + 1, result, "escaped_char")
                    # Keep next_c as-is (it's now a literal character)
                    i += 2
                    continue
                # \\ (line break) — blank both
                if next_c == "\\":
                    self._blank_range(chars, i, i + 2, result, "line_break")
                    i += 2
                    continue
                # \[ display math
                if next_c == "[":
                    end = self._find_closing(chars, i + 2, n, "\\]")
                    if end > 0:
                        self._blank_range(chars, i, end, result, "math_display")
                        i = end
                        continue
                # \( inline math
                if next_c == "(":
                    end = self._find_closing(chars, i + 2, n, "\\)")
                    if end > 0:
                        dummy = self.dummy_generator.generate()
                        self._dummy_range(chars, i, end, dummy, result, "math_inline")
                        i = end
                        continue

            # Display math: $$
            if c == "$" and i + 1 < n and chars[i + 1] == "$":
                end = self._find_closing(chars, i + 2, n, "$$")
                if end > 0:
                    self._blank_range(chars, i, end, result, "math_display")
                    i = end
                    continue

            # Inline math: $
            if c == "$":
                end = self._find_inline_math_end(chars, i + 1, n)
                if end > 0:
                    dummy = self.dummy_generator.generate()
                    self._dummy_range(chars, i, end, dummy, result, "math_inline")
                    i = end
                    continue

            # Command: \command
            if c == "\\" and i + 1 < n and (chars[i + 1].isalpha() or chars[i + 1] == "@"):
                consumed = self._process_command(chars, i, n, result, mode_stack)
                if consumed > 0:
                    i = consumed
                    continue

            # Non-breaking space: ~ → regular space
            if c == "~":
                chars[i] = " "
                i += 1
                continue

            # Tab → space
            if c == "\t":
                chars[i] = " "
                i += 1
                continue

            i += 1

        # Final pass: blank remaining unescaped { } [ ] (structural delimiters)
        # Already-blanked chars are spaces, so they're naturally skipped.
        i = 0
        while i < n:
            if chars[i] == "\\" and i + 1 < n:
                i += 2
                continue
            if chars[i] in "{}[]":
                result.ranges.append(
                    ScrapedRange(i, i + 1, ScrapedAction.IGNORE, "orphan_brace")
                )
                chars[i] = " "
            i += 1

        # Final pass 2: blank leading whitespace on every line.
        # In LaTeX, leading whitespace is structural indentation and never
        # appears in the rendered output. Keeping it causes esp_début_ligne
        # false positives from Grammalecte. We mark these as IGNORE ranges
        # so the server filters errors overlapping them.
        line_start = 0
        while line_start < n:
            line_end = line_start
            while line_end < n and text[line_end] != "\n":
                line_end += 1

            # Mark leading spaces/tabs as IGNORE ranges
            pos = line_start
            while pos < line_end and text[pos] in " \t":
                result.ranges.append(
                    ScrapedRange(pos, pos + 1, ScrapedAction.IGNORE, "leading_whitespace")
                )
                chars[pos] = " "
                pos += 1

            line_start = line_end + 1

        return "".join(chars)

    # ------------------------------------------------------------------
    # Command processing
    # ------------------------------------------------------------------

    def _process_command(
        self,
        chars: list[str],
        start: int,
        n: int,
        result: ScrapedDocument,
        mode_stack: list[tuple[str, str, int]],
    ) -> int:
        """Process a command starting at position `start` (which is '\\').

        Returns the position after the command, or 0 if not handled.
        """
        # Extract command name
        j = start + 1
        while j < n and (chars[j].isalpha() or chars[j] == "@"):
            j += 1

        if j == start + 1:
            return 0

        command_name = "".join(chars[start + 1:j])
        command_end = j

        # Check for star
        has_star = False
        if j < n and chars[j] == "*":
            has_star = True
            command_end = j + 1

        # --- \begin{env} and \end{env} ---
        if command_name in ("begin", "end"):
            return self._process_begin_end(
                chars, start, n, result, mode_stack, command_name, command_end
            )

        # --- \item ---
        if command_name == "item":
            # Blank \item and any [optional] argument
            end = command_end
            # Skip whitespace
            while end < n and chars[end] in " \t":
                end += 1
            # Optional [label]
            if end < n and chars[end] == "[":
                bracket_end = self._match_balanced(chars, end, n, "[", "]")
                if bracket_end > 0:
                    end = bracket_end
            self._blank_range(chars, start, end, result, "item")
            return end

        # --- Known commands from defaults ---
        if command_name in self._command_map:
            signatures = self._command_map[command_name]
            best_end = -1
            best_action = "Ignore"
            best_plural = False
            best_vowel = False

            for arg_types, action, plural, vowel, sig_has_star in signatures:
                # Skip starred signature if no star in source, and vice versa
                if sig_has_star != has_star:
                    continue

                match_end = self._match_arguments(chars, command_end, n, arg_types)
                if match_end is not None and match_end > best_end:
                    best_end = match_end
                    best_action = action
                    best_plural = plural
                    best_vowel = vowel

            if best_end > -1:
                if best_action == "Ignore":
                    self._blank_range(chars, start, best_end, result, "latex_command")
                    return best_end
                elif best_action == "Dummy":
                    dummy = self.dummy_generator.generate(
                        plural=best_plural, vowel=best_vowel
                    )
                    self._dummy_range(chars, start, best_end, dummy, result, "latex_command")
                    return best_end
                else:  # Default: blank command name only, keep argument content
                    self._blank_range(chars, start, command_end, result, "latex_command_name")
                    return command_end

        # --- Unknown command: blank name only, keep arguments ---
        self._blank_range(chars, start, command_end, result, "latex_command_name")
        return command_end

    def _process_begin_end(
        self,
        chars: list[str],
        start: int,
        n: int,
        result: ScrapedDocument,
        mode_stack: list[tuple[str, str, int]],
        command_name: str,
        command_end: int,
    ) -> int:
        """Handle \\begin{env} and \\end{env}."""
        # Match the {env_name} argument
        pos = command_end
        # Skip whitespace
        while pos < n and chars[pos] in " \t\n\r":
            pos += 1

        if pos >= n or chars[pos] != "{":
            # No argument — just blank the command name
            self._blank_range(chars, start, command_end, result, "latex_command_name")
            return command_end

        brace_end = self._match_balanced(chars, pos, n, "{", "}")
        if brace_end <= 0:
            self._blank_range(chars, start, command_end, result, "latex_command_name")
            return command_end

        env_name = "".join(chars[pos + 1:brace_end - 1])
        full_end = brace_end

        if command_name == "begin":
            # Check environment type
            if env_name in MATH_ENVIRONMENTS:
                # Blank \begin{env}, enter ignore mode
                self._blank_range(chars, start, full_end, result, "math_env_begin")
                mode_stack.append(("ignore", env_name, start))
                return full_end
            elif env_name in VERBATIM_ENVIRONMENTS:
                self._blank_range(chars, start, full_end, result, "verbatim_env_begin")
                mode_stack.append(("ignore", env_name, start))
                return full_end
            elif env_name in self._env_actions:
                action = self._env_actions[env_name]
                if action == "Ignore":
                    self._blank_range(chars, start, full_end, result, "env_begin")
                    mode_stack.append(("ignore", env_name, start))
                    return full_end
                else:  # Default or Dummy — blank marker, keep content
                    self._blank_range(chars, start, full_end, result, "env_begin")
                    mode_stack.append(("text", env_name, start))
                    return full_end
            else:
                # Unknown environment: blank \begin{env}, keep content
                self._blank_range(chars, start, full_end, result, "env_begin")
                mode_stack.append(("text", env_name, start))
                return full_end
        else:  # \end
            # Blank \end{env}
            self._blank_range(chars, start, full_end, result, "env_end")
            # Pop the mode stack if it matches
            if len(mode_stack) > 1:
                expected_env = mode_stack[-1][1]
                if env_name == expected_env:
                    mode_stack.pop()
                else:
                    # Mismatched — pop anyway to avoid stuck state
                    mode_stack.pop()
            return full_end

    # ------------------------------------------------------------------
    # Argument matching
    # ------------------------------------------------------------------

    def _match_arguments(
        self, chars: list[str], pos: int, n: int, arg_types: list[str]
    ) -> Optional[int]:
        """Match command arguments. Returns position after all args, or None."""
        current = pos

        for arg_type in arg_types:
            # Skip whitespace and comments between arguments
            while current < n:
                if chars[current] in " \t\n\r":
                    current += 1
                elif chars[current] == "%":
                    while current < n and chars[current] != "\n":
                        current += 1
                else:
                    break

            if current >= n:
                return None

            open_char = {"Brace": "{", "Bracket": "[", "Parenthesis": "("}[arg_type]
            close_char = {"Brace": "}", "Bracket": "]", "Parenthesis": ")"}[arg_type]

            if chars[current] != open_char:
                return None

            end = self._match_balanced(chars, current, n, open_char, close_char)
            if end <= 0:
                return None
            current = end

        return current

    def _match_balanced(
        self, chars: list[str], start: int, n: int, open_char: str, close_char: str
    ) -> int:
        """Match balanced delimiters. Returns position after closing char, or -1."""
        if start >= n or chars[start] != open_char:
            return -1

        depth = 1
        pos = start + 1

        while pos < n and depth > 0:
            c = chars[pos]
            if c == "\\":
                pos += 2
                continue
            if c == open_char:
                depth += 1
            elif c == close_char:
                depth -= 1
            elif c == "{" and open_char != "{":
                # Nested braces inside [...] or (...)
                inner_end = self._match_balanced(chars, pos, n, "{", "}")
                if inner_end > 0:
                    pos = inner_end
                    continue
            pos += 1

        return pos if depth == 0 else -1

    # ------------------------------------------------------------------
    # Math helpers
    # ------------------------------------------------------------------

    def _find_closing(self, chars: list[str], start: int, n: int, closer: str) -> int:
        """Find a closing delimiter, handling escaped chars.

        The closer itself may start with a backslash (e.g. '\\)'), so we
        check for the closer BEFORE skipping escaped characters.
        """
        pos = start
        closer_len = len(closer)
        while pos < n:
            # Check for closer first (it may start with backslash)
            if pos + closer_len <= n and "".join(chars[pos:pos + closer_len]) == closer:
                return pos + closer_len
            if chars[pos] == "\\":
                pos += 2
                continue
            pos += 1
        return -1

    def _find_inline_math_end(self, chars: list[str], start: int, n: int) -> int:
        """Find the closing $ for inline math, handling escaped \\$."""
        pos = start
        while pos < n:
            c = chars[pos]
            if c == "\\":
                pos += 2
                continue
            if c == "$":
                # Make sure it's not $$
                if pos + 1 < n and chars[pos + 1] == "$":
                    return -1  # This is display math, not inline
                return pos + 1
            if c == "\n":
                return -1  # Inline math doesn't span lines
            pos += 1
        return -1

    def _match_end_environment(
        self, chars: list[str], start: int, n: int
    ) -> Optional[tuple[str, int]]:
        """Match \\end{env_name} at position start. Returns (env_name, end_pos)."""
        if start + 4 >= n:
            return None
        if chars[start] != "\\" or chars[start + 1] != "e":
            return None
        # Match \end
        if "".join(chars[start:start + 4]) != "\\end":
            return None
        pos = start + 4
        # Skip whitespace
        while pos < n and chars[pos] in " \t":
            pos += 1
        if pos >= n or chars[pos] != "{":
            return None
        brace_end = self._match_balanced(chars, pos, n, "{", "}")
        if brace_end <= 0:
            return None
        env_name = "".join(chars[pos + 1:brace_end - 1])
        return (env_name, brace_end)

    # ------------------------------------------------------------------
    # Blanking helpers
    # ------------------------------------------------------------------

    def _blank_range(
        self,
        chars: list[str],
        start: int,
        end: int,
        result: ScrapedDocument,
        element_type: str,
    ) -> None:
        """Blank a range with spaces and record it."""
        result.ranges.append(
            ScrapedRange(start, end, ScrapedAction.IGNORE, element_type)
        )
        for k in range(start, end):
            chars[k] = " "

    def _dummy_range(
        self,
        chars: list[str],
        start: int,
        end: int,
        dummy: str,
        result: ScrapedDocument,
        element_type: str,
    ) -> None:
        """Replace a range with a dummy word padded with spaces."""
        result.ranges.append(
            ScrapedRange(start, end, ScrapedAction.DUMMY, element_type)
        )
        length = end - start
        if len(dummy) >= length:
            replacement = dummy[:length]
        else:
            replacement = dummy + " " * (length - len(dummy))
        for k in range(start, end):
            chars[k] = replacement[k - start]
