#!/usr/bin/env bash
# Install grammalecte-lsp for Zed (native or Flatpak)
# Usage: ./scripts/install.sh [--flatpak]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

FLATPAK=false
if [[ "${1:-}" == "--flatpak" ]]; then
    FLATPAK=true
fi

echo "=== grammalecte-lsp installer ==="
echo ""

# Detect Zed installation
if $FLATPAK; then
    ZED_EXT_DIR="$HOME/.var/app/dev.zed.Zed/data/zed/extensions/installed/grammalecte"
    echo "Mode: Flatpak"
else
    ZED_EXT_DIR="$HOME/.config/zed/extensions/installed/grammalecte"
    echo "Mode: Native"
fi

# Step 1: Install Python server
echo ""
echo "[1/3] Installing Python LSP server..."
if $FLATPAK; then
    flatpak run --command=sh dev.zed.Zed -c \
        "pip3 install --user --break-system-packages -e '$PROJECT_DIR/server'" 2>&1 | tail -3
else
    pip3 install --user -e "$PROJECT_DIR/server" 2>&1 | tail -3
fi

# Step 2: Build the WASM extension
echo ""
echo "[2/3] Building Zed extension (WASM)..."
cd "$PROJECT_DIR/extension"

# Check if wasm32-wasip2 target is installed
if ! rustup target list --installed | grep -q "wasm32-wasip2"; then
    echo "  Installing wasm32-wasip2 target..."
    rustup target add wasm32-wasip2
fi

# Build (unset LD_LIBRARY_PATH to avoid T3 Code libstdc++ conflicts)
env -u LD_LIBRARY_PATH cargo build --release --target wasm32-wasip2 2>&1 | tail -3

WASM_FILE="$PROJECT_DIR/extension/target/wasm32-wasip2/release/grammalecte_lsp.wasm"
if [[ ! -f "$WASM_FILE" ]]; then
    echo "Error: WASM build failed — file not found at $WASM_FILE"
    exit 1
fi

# Step 3: Install the extension
echo ""
echo "[3/3] Installing extension to $ZED_EXT_DIR..."
mkdir -p "$ZED_EXT_DIR"
cp "$PROJECT_DIR/extension/extension.toml" "$ZED_EXT_DIR/extension.toml"
cp "$WASM_FILE" "$ZED_EXT_DIR/extension.wasm"

echo ""
echo "=== Done! ==="
echo "Restart Zed to load the extension."
echo ""
echo "Grammalecte will be auto-downloaded on first use."
