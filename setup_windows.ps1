# DSO2512G-Emulator (EMU-01) — Reproducible Windows setup & check script
# Usage: pwsh -File setup_windows.ps1   (or powershell -ExecutionPolicy Bypass -File setup_windows.ps1)
$ErrorActionPreference = "Stop"

Write-Host "==> Checking Python 3.10+..."
python --version

if (-not (Test-Path ".venv")) {
    Write-Host "==> Creating virtual environment (.venv)..."
    python -m venv .venv
}

Write-Host "==> Installing pinned dependencies..."
& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
& ".\.venv\Scripts\python.exe" -m pip install --no-build-isolation -e .

Write-Host "==> Verifying tkinter availability..."
& ".\.venv\Scripts\python.exe" -c "import tkinter; print('tkinter OK:', tkinter.TkVersion)"

Write-Host "==> Running automated test suite..."
& ".\.venv\Scripts\python.exe" -m pytest -v

Write-Host ""
Write-Host "Setup complete! Launch examples:"
Write-Host "  .\.venv\Scripts\python.exe -m dso_emu --gui"
Write-Host "  .\.venv\Scripts\python.exe -m dso_emu <path-to-local-v10_app.bin> --trace-txt traces\r25.txt"
