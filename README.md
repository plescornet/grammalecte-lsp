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

The LSP server accepts configuration via Zed's `settings.json`. All rules are **enabled by default** — you only need to add config to disable things.

### Zed settings.json

```json
{
  "lsp": {
    "grammalecte-lsp": {
      "settings": {
        "grammalecte": {
          "enabled": true,
          "options": {
            "nbsp": false,
            "typo": false
          },
          "disabledRules": ["doublon"],
          "dictionary": ["VHDL", "Grammalecte", "CQFD"]
        }
      }
    }
  }
}
```

Configuration changes are applied immediately — all open documents are re-checked automatically.

### Available Grammalecte options

| Group | Options | Default |
|-------|---------|---------|
| `basic` | `typo`, `apos`, `esp`, `nbsp`, `tu`, `maj`, `num`, `virg`, `unit`, `nf`, `liga`, `mapos`, `chim`, `ocr` | all on except `apos`, `mapos` |
| `gramm` | `conf`, `sgpl`, `gn` | all on |
| `verbs` | `infi`, `gv`, `ppas`, `imp`, `inte`, `vmode` | all on |
| `style` | `bs`, `pleo`, `redon1`, `redon2`, `neg` | `bs`, `pleo` on |
| `misc` | `date`, `mc` | on |
| `debug` | `idrule` | off |

### Configuration keys

| Key | Type | Description |
|-----|------|-------------|
| `enabled` | bool | Enable/disable the checker entirely |
| `options` | object | Grammalecte rule options (e.g. `{"nbsp": false}`) |
| `disabledRules` | string[] | Rule IDs to disable (e.g. `["doublon"]`) |
| `dictionary` | string[] | Words to add to the custom dictionary |
| `externalFiles` | object | External file paths for persistence (see below) |

### External files (persistence for quick fixes)

Following the **ltex-ls-plus pattern**, quick fixes like "Add to dictionary" and "Disable rule" persist to external text files. Default paths:

- `~/.config/grammalecte/dictionary.txt` — one word per line
- `~/.config/grammalecte/disabled_rules.txt` — one rule ID per line

These files are read on server startup and merged with settings.json config. Lines starting with `#` are comments.

To override the paths:

```json
{
  "lsp": {
    "grammalecte-lsp": {
      "settings": {
        "grammalecte": {
          "externalFiles": {
            "dictionary": ["~/.my-dict.txt", "./project-words.txt"],
            "disabledRules": ["./project-rules.txt"]
          }
        }
      }
    }
  }
}
```

The server writes to the **first** file in each list (ltex-ls-plus behavior). Project-local paths (e.g. `./project-words.txt`) can be committed to git for team sharing.

### Examples

**Disable non-breaking space checks** (they don't matter in Markdown rendering):
```json
{
  "lsp": {
    "grammalecte-lsp": {
      "settings": {
        "grammalecte": {
          "options": { "nbsp": false, "esp": false }
        }
      }
    }
  }
}
```

**Add acronyms to dictionary:**
```json
{
  "lsp": {
    "grammalecte-lsp": {
      "settings": {
        "grammalecte": {
          "dictionary": ["AJ", "CQFD", "NPI", "PRU", "ARR", "VRR", "HP"]
        }
      }
    }
  }
}
```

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
