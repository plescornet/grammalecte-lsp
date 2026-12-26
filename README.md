# grammalecte-lsp

French grammar and spelling checking for [Zed](https://zed.dev), powered by [Grammalecte](https://grammalecte.net). Designed as a lightweight alternative to LanguageTool/ltex for French text.

> **Disclaimer:** This is an independent, unofficial project. Its author has no affiliation with, endorsement from, or connection to the [Grammalecte](https://grammalecte.net) project or its authors.

**Version 0.3.3** — Plain text, Markdown & LaTeX support, with user-configurable LaTeX handling.

## Features

- **Plain text** — full grammar and spelling checking
- **Markdown** — smart scraping: code blocks, inline code, math (`$...$`), tables, links, images, HTML, front matter are handled without false positives
- **LaTeX** — character-by-character scanner with the same defaults as ltex-ls: 642 command signatures, 11 environments, 102 babel language mappings. Comments, inline/display math, verbatim and math environments are handled automatically
- **LaTeX user configuration** — override any command/environment action (`ignore`, `dummy`, `default`) via settings or external files, ltex-ls style
- **Table cells** — each cell is checked independently (no cross-cell interference)
- **Quick fixes** — apply Grammalecte suggestions, add words to dictionary, disable rules
- **Persistent config** — dictionary, disabled rules and LaTeX overrides persist across sessions via external files (ltex-ls-plus pattern)
- **Dummy words** — inline code and math replaced by language-aware placeholders (`Jimmy-0` in French) to preserve sentence structure

## Quick Start (build from source)

### Prerequisites

- Python 3.10+
- Rust with `wasm32-wasip2` target
- [Zed](https://zed.dev) editor

### 1. Install the LSP server

```bash
# From PyPI (when published)
pip install grammalecte-lsp

# Or from source
git clone https://github.com/plescornet/grammalecte-lsp.git
cd grammalecte-lsp/server
pip install -e .
```

[Grammalecte](https://grammalecte.net) is auto-downloaded on first use.

### 2. Build the Zed extension

```bash
cd extension
rustup target add wasm32-wasip2
cargo build --release --target wasm32-wasip2
```

### 3. Install in Zed

**Native Zed:**
```bash
mkdir -p ~/.config/zed/extensions/installed/grammalecte
cp extension/extension.toml ~/.config/zed/extensions/installed/grammalecte/
cp extension/target/wasm32-wasip2/release/grammalecte_lsp.wasm \
   ~/.config/zed/extensions/installed/grammalecte/extension.wasm
```

**Zed Flatpak:**
```bash
ZED_DIR="~/.var/app/dev.zed.Zed/data/zed/extensions/installed/grammalecte"
mkdir -p "$ZED_DIR"
cp extension/extension.toml "$ZED_DIR/"
cp extension/target/wasm32-wasip2/release/grammalecte_lsp.wasm "$ZED_DIR/extension.wasm"

# Also install Python packages in the Flatpak sandbox:
flatpak run --command=sh dev.zed.Zed -c "pip3 install --user --break-system-packages -e ~/path/to/grammalecte-lsp/server"
```

Restart Zed. Open a `.md`, `.txt` or `.tex` file — diagnostics appear automatically.

### Using the install script

```bash
./scripts/install.sh            # Native Zed
./scripts/install.sh --flatpak  # Flatpak Zed
```

## Using with other editors

The LSP server is a standalone Python package — any LSP-compatible editor can use it.

### Install the server

```bash
pip install grammalecte-lsp        # From PyPI (when published)
# or
git clone https://github.com/plescornet/grammalecte-lsp.git
cd grammalecte-lsp/server && pip install -e .
```

Verify the installation:
```bash
grammalecte-lsp --version
grammalecte-lsp --check myfile.md   # Test outside LSP mode
```

### Neovim (with nvim-lspconfig)

```lua
-- ~/.config/nvim/after/lsp/grammalecte.lua
return {
  cmd = { "grammalecte-lsp" },
  filetypes = { "markdown", "text", "plaintex", "tex" },
  root_markers = { ".git" },
  settings = {
    grammalecte = {
      options = { nbsp = false },
      dictionary = { "VHDL", "CQFD" },
    },
  },
}
```

Or with `lspconfig` directly:
```lua
require("lspconfig").grammalecte_lsp.setup({
  cmd = { "grammalecte-lsp" },
  filetypes = { "markdown", "text", "tex" },
})
```

### Helix

Add to `~/.config/helix/languages.toml`:
```toml
[[language]]
name = "markdown"
language-servers = ["grammalecte-lsp"]

[[language]]
name = "latex"
language-servers = ["grammalecte-lsp"]

[language-server.grammalecte-lsp]
command = "grammalecte-lsp"
```

### VS Code

Use a generic LSP client extension, or create a minimal extension with:
```json
{
  "contributes": {
    "configuration": {
      "grammalecte.trace.server": { "type": "string", "default": "off" }
    }
  }
}
```
And point the LSP client to `grammalecte-lsp` as the server command.

### Emacs (with eglot)

```elisp
(add-to-list 'eglot-server-programs
             '((text-mode markdown-mode latex-mode) . ("grammalecte-lsp")))
```

### Generic configuration (all editors)

The server accepts configuration via LSP `initializationOptions` and `workspace/didChangeConfiguration`. The expected format:

```json
{
  "grammalecte": {
    "enabled": true,
    "options": { "nbsp": false, "typo": true },
    "disabledRules": ["doublon"],
    "dictionary": ["VHDL", "CQFD"],
    "externalFiles": {
      "dictionary": ["~/.config/grammalecte/dictionary.txt"],
      "disabledRules": ["~/.config/grammalecte/disabled_rules.txt"],
      "latexCommands": ["~/.config/grammalecte/latex_commands.txt"],
      "latexEnvironments": ["~/.config/grammalecte/latex_environments.txt"]
    }
  }
}
```

Or without the `grammalecte` wrapper key (the server accepts both formats).

## Configuration (Zed)

All rules are **enabled by default**. Add config to Zed's `settings.json` to customize:

```json
{
  "lsp": {
    "grammalecte-lsp": {
      "settings": {
        "grammalecte": {
          "options": {
            "nbsp": false
          },
          "dictionary": ["VHDL", "CQFD"],
          "externalFiles": {
            "dictionary": ["./project-words.txt"]
          }
        }
      }
    }
  }
}
```

Changes apply immediately — open documents are re-checked automatically.

### LaTeX configuration

LaTeX commands and environments follow the **ltex-ls defaults** (642 command signatures, 11 environments). Override any of them, or declare your own:

```json
{
  "lsp": {
    "grammalecte-lsp": {
      "settings": {
        "grammalecte": {
          "latexCommands": {
            "\\zcref{}": "dummy",
            "\\ocaml{}": "ignore",
            "\\enquote{}": "default"
          },
          "latexEnvironments": {
            "ocamlcode": "ignore",
            "competences": "default"
          }
        }
      }
    }
  }
}
```

**Actions:**

| Action | Command | Environment |
|--------|---------|-------------|
| `default` | Name blanked, arguments kept (checked) | Arguments blanked, content kept (checked) |
| `ignore` | Whole command + arguments blanked | Everything blanked (args + content) |
| `dummy` | Replaced by a dummy word (`Jimmy-N`) | — |

**Command prototype format:** `\cite{}`, `\cite[]{}`, `\href{}{}`, `\Autocites()()[][]{}()`
- `{}` = mandatory argument (braces), `[]` = optional argument (brackets), `()` = parentheses
- `*` suffix for starred variants (e.g. `\cite*{}`)

User entries override the defaults for the same signature. Unknown commands default to `default` (name blanked, arguments checked).

**LaTeX-specific disabled rules:** six nbsp rules (`nbsp_avant_*`, `nbsp_ajout_avant_*`, `unit_nbsp_*`) are disabled by default on LaTeX documents, because babel handles them in the rendered output. Override via `latexDisabledRules`:

```json
{
  "grammalecte": {
    "latexDisabledRules": ["nbsp_avant_deux_points"]
  }
}
```

### Quick fixes

Right-click on a diagnostic (or `Ctrl+.`):

| Action | Description |
|--------|-------------|
| **Remplacer par « ... »** | Apply a Grammalecte suggestion |
| **Ajouter au dictionnaire** | Persist word to `~/.config/grammalecte/dictionary.txt` |
| **Désactiver la règle** | Persist rule ID to `~/.config/grammalecte/disabled_rules.txt` |
| **Ignorer la commande** (LaTeX) | Persist the enclosing command as `ignore` in `latex_commands.txt` |
| **Remplacer la commande par un dummy** (LaTeX) | Persist the enclosing command as `dummy` |
| **Ignorer l'environnement** (LaTeX) | Persist the enclosing environment as `ignore` in `latex_environments.txt` |

The LaTeX actions detect the innermost command/environment containing the diagnostic (nested commands are supported) and re-check open documents immediately. Re-applying an action on the same command replaces the existing line in the file.

### External files (persistence)

Configuration persists to external text files (ltex-ls-plus pattern):

- `~/.config/grammalecte/dictionary.txt` — one word per line
- `~/.config/grammalecte/disabled_rules.txt` — one rule ID per line
- `~/.config/grammalecte/latex_commands.txt` — one `prototype=action` per line (e.g. `\zcref{}=dummy`)
- `~/.config/grammalecte/latex_environments.txt` — one `name=action` per line (e.g. `ocamlcode=ignore`)

`#` starts a comment in the LaTeX files. Override paths via `externalFiles` in settings. Project-local paths (e.g. `./project-words.txt`) can be committed to git for team sharing.

### Grammalecte options

| Group | Options |
|-------|---------|
| `basic` | `typo`, `apos`, `esp`, `nbsp`, `tu`, `maj`, `num`, `virg`, `unit`, `nf`, `liga`, `mapos`, `chim`, `ocr` |
| `gramm` | `conf`, `sgpl`, `gn` |
| `verbs` | `infi`, `gv`, `ppas`, `imp`, `inte`, `vmode` |
| `style` | `bs`, `pleo`, `redon1`, `redon2`, `neg` |
| `misc` | `date`, `mc` |

## Architecture

```
┌─────────────┐     LSP      ┌──────────────────┐
│     Zed     │◄────────────►│  grammalecte-lsp │
│  extension  │              │   (pygls server) │
│  (Rust/WASM)│              └────────┬─────────┘
└─────────────┘                       │
                             ┌────────▼─────────┐
                             │  Scraping layer  │
                             │ Markdown, LaTeX  │
                             └────────┬─────────┘
                                      │
                             ┌────────▼─────────┐
                             │   Grammalecte    │
                             │  (native Python) │
                             └──────────────────┘
```

### Offset-preserving scraping

Ignored markup is replaced with spaces or dummy words of the **same length**, so offsets map 1:1 — no mapping table needed. Table cells are extracted as independent segments with their own offset mapping.

## Development

```bash
# Run tests
cd server
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python3 -m pytest tests/ -v

# Build extension
cd extension
cargo build --release --target wasm32-wasip2
```

## Roadmap

### Released

- **v0.1.x** — Plain text & Markdown: scraping (code, math, tables, lists, blockquotes, links, images, HTML), independent table cell checking, quick fixes, persistent config via external files
- **v0.2.0** — LaTeX support: character-by-character scraper, 642 command signatures + 11 environments from ltex-ls defaults, `ignore`/`dummy`/`default` actions, math & verbatim detection
- **v0.3.0** — LaTeX user configuration: `latexCommands` / `latexEnvironments` settings + external files, user config overrides defaults, LaTeX-specific disabled rules
- **v0.3.1** — CLI `--check` detects LaTeX files and matches LSP behavior (persistent config, `latexDisabledRules`)
- **v0.3.2** — LaTeX quick fixes: "Ignore command" / "Replace with dummy" / "Ignore environment" code actions, persisted to the external files
- **v0.3.3** — "Add to dictionary" quick fix accepts words with digits, apostrophes and hyphens (e.g. MP2I)

### Next

- **v0.4.x** — Finishing touches: babel (`otherlanguage` blocks), beamer, tikz, minted/listings options
- **v0.5.0** — Magic comments: `% grammalecte: disable` / `enable` / `disable-next-line` / `disable-file`, Markdown `<!-- grammalecte: disable -->`

See [docs/roadmap-latex.md](docs/roadmap-latex.md) for the detailed LaTeX roadmap.

### Future / not planned

- **English (and other languages)** — Grammalecte is a French-only checker. No English grammar engine or dictionary is planned; use ltex/LanguageTool alongside for English text
- **Zed registry publication** — under consideration; requires packaging the Python server as standalone downloadable binaries

## License

GPL-3.0 — see [LICENSE](LICENSE). Required for compatibility with Grammalecte (GPL-3.0).
