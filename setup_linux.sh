#!/usr/bin/env bash
# DSO2512G-Emulator (EMU-01) — Reproducible Linux setup & check script
set -euo pipefail

echo "==> Checking Python 3.10+..."
python3 --version

if [ ! -d ".venv" ]; then
    echo "==> Creating virtual environment (.venv)..."
    python3 -m venv .venv
fi

echo "==> Installing pinned dependencies..."
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install --no-build-isolation -e .

echo "==> Checking tkinter availability (optional for CLI, required for --gui)..."
if .venv/bin/python -c "import tkinter; print('tkinter OK:', tkinter.TkVersion)" 2>/dev/null; then
    true
else
    echo "NOTE: tkinter not installed. On Debian/Ubuntu run: sudo apt-get install python3-tk"
fi

echo "==> Running automated test suite..."
.venv/bin/python -m pytest -v

echo ""
echo "Setup complete! Launch examples:"
echo "  .venv/bin/python -m dso_emu --gui"
echo "  .venv/bin/python -m dso_emu <path-to-local-v10_app.bin> --trace-txt traces/r25.txt"
