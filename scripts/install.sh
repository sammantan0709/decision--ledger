#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$HOME/.decision-ledger"
BIN_DIR="$HOME/bin"

mkdir -p "$APP_DIR" "$BIN_DIR"

cp "$(dirname "$0")/../ledger.py" "$APP_DIR/ledger.py"
chmod +x "$APP_DIR/ledger.py"

ln -sf "$APP_DIR/ledger.py" "$BIN_DIR/ledger"

echo "Installed ledger CLI."
echo "- Script: $APP_DIR/ledger.py"
echo "- Symlink: $BIN_DIR/ledger"
echo

echo "Next steps:"
echo "1) pip install -r requirements.txt"
echo "2) ledger init --spreadsheet-id <YOUR_SHEET_ID>"
echo "3) Put credentials at $APP_DIR/credentials.json"
