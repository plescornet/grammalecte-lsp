<img src="assets/icon.svg" width="64" height="64" alt="">

# grammalecte-lsp

LSP server for French grammar and spelling checking with [Grammalecte](https://grammalecte.net), designed as a replacement for LanguageTool/ltex in [Zed](https://zed.dev).

## Status: POC (Step 1)

- **Plain text** support: full
- **Markdown** support: code blocks (fenced + indented), inline code, link URLs, images, HTML tags/comments, front matter, reference definitions are scraped (ignored)
- **LaTeX** support: planned for step 2 (ignore/dummy rules for commands and environments, inspired by ltex)

## Architecture

```
┌─────────────┐     LSP      ┌──────────────────┐
│     Zed     │◄────────────►│  grammalecte-lsp │
│  extension  │              │   (pygls server) │
│  (Rust/WASM)│              └────────┬─────────┘
└─────────────┘                       │
                             ┌────────▼─────────┐
                             │  Scraping layer  │
                             │  (Markdown, ...) │
                             └────────┬─────────┘
                                      │
                             ┌────────▼─────────┐
                             │   Grammalecte    │
                             │  (native Python) │
                             └──────────────────┘
```

### Key design decision: offset-preserving scraping

Instead of building an offset mapping table, the scraping layer **replaces ignored markup with spaces of the same length**. This means offsets in the scraped text map 1:1 to offsets in the original document — no mapping table needed.

Errors that overlap with scraped ranges are filtered out (they are artifacts of the blanking, not real errors).

## Project structure

```
grammalecte-lsp/
├── server/                    # Python LSP server
│   ├── grammalecte_lsp/
│   │   ├── checker.py         # Grammalecte native API wrapper
│   │   ├── server.py          # pygls LSP server
│   │   └── scraping/
│   │       ├── base.py        # Base scraper + offset preservation
│   │       ├── markdown.py    # Markdown scraper
│   │       └── __init__.py
│   ├── tests/
│   │   ├── test_scraping.py   # 14 tests
│   │   ├── test_checker.py    # 10 tests
│   │   └── test_lsp_e2e.py    # End-to-end LSP test
│   └── pyproject.toml
├── extension/                 # Zed extension (Rust → WASM)
│   ├── extension.toml
│   ├── Cargo.toml
│   └── src/
│       └── lib.rs
├── docs/
│   └── research.md            # Research findings
└── README.md
```

## Installation

### Prerequisites

- Python 3.10+
- Rust with `wasm32-wasip1` target (for building the Zed extension)

### 1. Install the LSP server

```bash
cd server
python3 -m venv .venv
.venv/bin/pip install -e .
```

Grammalecte will be auto-downloaded and installed on first use.

### 2. Build the Zed extension

```bash
cd extension
rustup target add wasm32-wasip1
cargo build --target wasm32-wasip1 --release
```

### 3. Install in Zed

```bash
# Create the extension package
cd extension
tar -czf grammalecte-lsp.tar.gz \
  -C target/wasm32-wasip1/release grammalecte_lsp.wasm \
  -C . extension.toml

# Install in Zed (dev mode)
# Option A: copy to Zed extensions directory
mkdir -p ~/.config/zed/extensions/installed/grammalecte
cp grammalecte-lsp.tar.gz ~/.config/zed/extensions/installed/grammalecte/

# Option B: use `zed --install-extension` (if available)
# zed --install-extension grammalecte-lsp.tar.gz
```

## Configuration

The LSP server accepts configuration via `workspace/didChangeConfiguration`:

```json
{
  "grammalecte": {
    "enabled": true,
    "options": {
      "html": true,
      "latex": true,
      "apos": false
    },
    "disabledRules": ["doublon"],
    "dictionary": ["VHDL", "Grammalecte"]
  }
}
```

### Available Grammalecte options

| Group | Options |
|-------|---------|
| `basic` | `typo`, `apos`, `esp`, `nbsp`, `tu`, `maj`, `num`, `virg`, `unit`, `nf`, `liga`, `mapos`, `chim`, `ocr` |
| `gramm` | `conf`, `sgpl`, `gn` |
| `verbs` | `infi`, `gv`, `ppas`, `imp`, `inte`, `vmode` |
| `style` | `bs`, `pleo`, `redon1`, `redon2`, `neg` |
| `misc` | `date`, `mc` |
| `debug` | `idrule` |

## Testing

```bash
cd server
.venv/bin/python3 -m pytest tests/ -v
```

## Roadmap

### Step 1 — POC (current)
- [x] Plain text checking
- [x] Markdown scraping (code blocks, links, images, HTML)
- [x] LSP server with pygls
- [x] Zed extension (Rust/WASM)
- [x] Tests (24 unit + e2e)

### Step 2 — LaTeX support (planned)
- [ ] LaTeX scraper (commands, environments, math blocks)
- [ ] Configurable ignore/dummy/default rules per command (like `ltex.latex.commands`)
- [ ] Configurable ignore/default rules per environment (like `ltex.latex.environments`)
- [ ] Math environment detection (`$...$`, `$$...$$`, `\[...\]`, `\begin{equation}...`)
- [ ] Zed settings UI for LaTeX configuration

## Research

See [docs/research.md](docs/research.md) for detailed findings on Grammalecte's API, ltex-ls architecture, and Zed extension development.

## License

MIT
