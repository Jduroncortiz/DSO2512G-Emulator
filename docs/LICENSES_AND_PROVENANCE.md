# Licenses and Provenance Inventory (EMU-01)

This inventory documents what is included in `DSO2512G-Emulator` and what is explicitly excluded.

## Included (Original Work — MIT License)

- All Python source code under `src/dso_emu/`
- Automated test suite under `tests/` (uses only small hand-assembled synthetic ARM instructions; zero proprietary bytes)
- Setup scripts (`setup_windows.ps1`, `setup_linux.sh`) and documentation under `docs/`

Register addresses and boot handover facts are referenced strictly as factual interoperability metadata from the public `DSO2512G-Firmware` documentation (`docs/HARDWARE_ARCHITECTURE.md`, `docs/FPGA_PROTOCOL.md`, `v10_firmware/shared_f1c100s/include/*.h`).

## Runtime Dependencies (Installed via PyPI, Not Vendored)

| Package | Version | License | Purpose |
|---|---|---|---|
| `unicorn` | `2.1.1` | GPL-2.0 | ARM926EJ-S CPU execution engine |
| `capstone` | `5.0.3` | BSD-3-Clause | Disassembly in debugger & trace tail |
| `pyelftools` | `0.31` | Public Domain / Unlicense | ELF32 ARM loader |
| `pytest` | `9.1.1` | MIT | Automated test suite |
| `tkinter` | Python stdlib | PSF | Cross-platform desktop debugger GUI |

## Explicitly Excluded (Never Committed or Distributed)

- Proprietary factory firmware images or update files
- Private flash dumps, lock blocks, calibration blocks, or UID data
- Locally built firmware images containing stock-derived tables (`v10_app.bin`, `v10_app.elf`, `v10_app_DIAG.bin`, etc.)
- Generated execution traces containing disassembled proprietary firmware instructions (gitignored under `traces/`)
- Third-party decompilation archives or unlicensed research bundles
