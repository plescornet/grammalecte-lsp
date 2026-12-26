# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.3] — 2026-12-26

### Fixed
- « Ajouter au dictionnaire » code action now accepts words with digits,
  apostrophes and hyphens (e.g. "MP2I", "aujourd'hui", "arc-en-ciel").
  Previously an `isalpha()` gate silently excluded them. Multi-word spans
  and punctuation-only ranges are still rejected.

## [0.3.2] — 2026-12-26

### Added
- **LaTeX quick fixes** (Phase 4 of the LaTeX roadmap)
  - « Ignorer la commande » code action: persist the enclosing command as
    `ignore` in `latex_commands.txt`
  - « Remplacer la commande par un dummy » code action: persist as `dummy`
  - « Ignorer l'environnement » code action: persist in `latex_environments.txt`
  - Offered on any diagnostic inside a LaTeX command or environment;
    the innermost command/environment is detected (nested commands supported)
  - Re-applying an action on the same command replaces the existing line
    (upsert) instead of duplicating it; comments are preserved
  - Open documents are re-checked immediately after the change
- 19 new tests (96 total)

## [0.3.1] — 2026-12-24

### Fixed
- CLI `--check` now detects LaTeX files (`.tex`, `.latex`) and uses the LaTeX
  scraper instead of plain text
- CLI `--check` now loads the persistent configuration (dictionary, disabled
  rules, LaTeX overrides from external files) and applies `latexDisabledRules`,
  so its output matches LSP behavior

### Changed
- Docs: research notes lightened (qualitative findings only, no metrics),
  README and roadmap updated to reflect the current state

## [0.3.0] — 2026-12-23

### Added
- **User configuration for LaTeX** (Phase 3 of the LaTeX roadmap)
  - `latexCommands` setting: override command actions (`\zcref{}=dummy`, `\ocaml{}=ignore`)
  - `latexEnvironments` setting: override environment actions (`ocamlcode=ignore`)
  - External files: `~/.config/grammalecte/latex_commands.txt` and `latex_environments.txt`
  - Format: `prototype=action` per line, `#` for comments
- **LaTeX-specific disabled rules**: `nbsp_avant_*`, `nbsp_ajout_avant_*`, `unit_nbsp_*`
  disabled by default for LaTeX documents (handled by babel in rendered output)
  - Configurable via `latexDisabledRules`
- User config merges with ltex-ls defaults (user entries take priority)
- Scraper cache invalidated on configuration change

### Fixed
- Action "default" on known commands: blank command name, keep argument content
  (previously the entire command was left unchanged)

## [0.2.0] — 2026-12-23

### Added
- **LaTeX support** with the same defaults as ltex-ls (Phases 1-2 of the LaTeX roadmap)
  - `LatexScraper`: character-by-character scanner (like ltex-ls), offset-preserving
  - 642 command signatures extracted from ltex-ls Kotlin sources
  - 11 default environments + 102 babel language mappings
  - Actions: `Ignore` (blank all), `Dummy` (replace with `Jimmy-N`), `Default` (blank name, keep args)
- LaTeX language added to Zed extension
- Handling of: comments (`%`), inline math (`$...$`, `\(...\)`), display math (`$$...$$`, `\[...\]`),
  math environments, verbatim environments, `\begin{env}`/`\end{env}`, `\item`, orphan braces
- Leading whitespace blanked (eliminates `esp_debut_ligne` false positives)
- `~` (non-breaking space) replaced with regular space
- 20 new LaTeX tests (65 total)
- LaTeX roadmap: `docs/roadmap-latex.md`

### Fixed
- Missing `[lib]` section in `extension.toml` — Zed was not loading the WASM binary,
  so the LSP was never registered for LaTeX files
- Hardcoded binary path fallbacks in WASM extension — `worktree.which()` may fail
  inside the Flatpak sandbox where PATH differs from the host

## [0.1.1] — 2026-12-22

### Added
- Code actions (quick fixes): apply suggestions, add to dictionary, disable rule
- Persistent configuration via external files (ltex-ls-plus pattern)
  - Default: `~/.config/grammalecte/dictionary.txt` and `disabled_rules.txt`
  - Configurable via `externalFiles` in settings.json
- Independent table cell checking (each cell checked as separate segment)
- Debouncing (500ms) on document changes to avoid re-checking on every keystroke
- Install script (`scripts/install.sh`) for native and Flatpak Zed
- GitHub Actions CI (Python tests, WASM build, release packaging)
- GPL-3.0 LICENSE

### Fixed
- Diagnostics disappearing on file modification (incremental sync bug — used
  `content_changes[0].text` instead of workspace `doc.source`)
- Code actions not working in Zed (`codeAction/resolve` not supported —
  replaced with `Command` + `workspace/executeCommand`)
- False positives from Markdown tables (31 `esp_milieu_ligne` eliminated)
- False positives from list markers (`- `, `* `, `1. `) detected as dialogue dashes
- False positives from blockquote markers (`> `)
- False positives from lazy continuation indentation
- Math regex false positive on `$<$`, `$>` (comparison operators)
- WASM build target: `wasm32-wasip1` → `wasm32-wasip2` (Component Model required by Zed)
- `zed_extension_api` 0.1.0 → 0.7.0
- Build backend: hatchling → setuptools (editable install compatibility)

### Changed
- Dummy words for inline code and math (language-aware: `Jimmy-N` in French,
  inspired by ltex-ls) instead of blank spaces — preserves sentence structure
- Table rows are blanked in main text flow but cell content is extracted and
  checked independently

## [0.1.0] — 2026-12-22

### Added
- Initial POC release
- Plain text grammar and spelling checking via Grammalecte
- Markdown scraping (code blocks, inline code, math, links, images, HTML,
  front matter, reference definitions)
- LSP server with pygls 3.0
- Zed extension (Rust → WASM Component)
- Dummy word generation (language-aware)
- 45 unit tests + end-to-end LSP test
