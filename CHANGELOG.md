# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
