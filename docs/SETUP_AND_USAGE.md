# Setup and Usage (Windows & Linux)

## Requirements

- **Python**: 3.10 or newer (tested on Python 3.13.2 on Windows 11 x64).
- **Dependencies** (pinned in `requirements.txt`):
  - `unicorn==2.1.1` (GPL-2.0)
  - `capstone==5.0.3` (BSD-3-Clause)
  - `pyelftools==0.31` (Unlicense / Public Domain)
  - `pytest==9.1.1` (MIT)
- **Desktop Frontend**: Python standard library `tkinter` (bundled on Windows; on Debian/Ubuntu install `python3-tk` if missing).

## Windows Setup

```powershell
cd C:\GitHub\DSO2512G-Emulator
powershell -ExecutionPolicy Bypass -File setup_windows.ps1
```

## Linux Setup

```bash
cd DSO2512G-Emulator
bash setup_linux.sh
```

## Running the Emulator

### 1. Minimal Desktop Debugger GUI
- Windows: `.\.venv\Scripts\python.exe -m dso_emu --gui`
- Linux: `.venv/bin/python -m dso_emu --gui`

### 2. CLI Headless Execution & Trace Export
```bash
python -m dso_emu /path/to/local/v10_app.bin \
  --max-insns 200000 \
  --trace-json traces/r25_r1.trace.json \
  --trace-txt traces/r25_r1.trace.txt \
  --disasm
```

Options:
- `--board v10.1.1-iii` (default; `v9.14` is a placeholder).
- `--base 0x80000000` (raw `.bin` load address).
- `--entry 0x80000000` (override entry PC).
- `--sha256 <hex>` (enforce SHA-256 verification before execution).
- `--breakpoint 0x80001234` (repeatable).
- `--permissive-mmio` (continue and log unmapped/unsupported MMIO instead of halting immediately).

## Automated Tests

```bash
pytest -v
```
