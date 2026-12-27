# DSO2512G-Emulator (EMU-01)

Cross-platform Allwinner F1C100s (ARM926EJ-S) firmware emulator for the DSO2512G oscilloscope.

> **Status: EMU-01 Technical Review Gate — NOT physically validated.**
> This is a parallel development project supporting — not replacing — [`DSO2512G-Firmware`](https://github.com/Jduroncortiz/DSO2512G-Firmware).
> No proprietary factory firmware, flash dumps, or stock-derived tables are distributed in this repository.

## Architecture

```
src/dso_emu/
├── cpu/        # Abstract CpuEngine + Unicorn Engine ARM926EJ-S backend
├── bus/        # MemoryBus with explicit MMIO tracing and strict fault reporting
├── soc/        # Allwinner F1C100s peripheral models (CCU, PIO, TMR/WDOG, PWM, LRADC, UART, SPI, stubs)
├── boards/     # V10.1.1-III (active) and V9.14 (placeholder) board profiles
├── fpga/       # V10 big-endian SPI1 FPGA register model
├── loader/     # Raw .bin / .EXE-wrapped / ELF32-ARM loader with SHA-256 verification
├── signals/    # Virtual signal source interface (stubbed for EMU-02)
├── debug/      # ExecutionTracer, breakpoints, JSON & text trace export
├── gui/        # Minimal cross-platform Tkinter debugger frontend
├── machine.py  # High-level EmulatorMachine orchestrator
└── __main__.py # CLI + --gui entry point
```

## Quick Start

### Windows
```powershell
powershell -ExecutionPolicy Bypass -File setup_windows.ps1
.\.venv\Scripts\python.exe -m dso_emu --gui
```

### Linux
```bash
bash setup_linux.sh
.venv/bin/python -m dso_emu --gui
```

### CLI Execution with Trace Export
```bash
python -m dso_emu <local-path-to-v10_app.bin> \
  --max-insns 200000 \
  --trace-json traces/r25_r1.trace.json \
  --trace-txt traces/r25_r1.trace.txt \
  --disasm
```

## Documentation

- [Engine Selection & Feasibility Report](docs/ENGINE_FEASIBILITY.md)
- [Hardware-Model Coverage Matrix](docs/HARDWARE_MODEL_MATRIX.md)
- [Windows & Linux Setup and Usage](docs/SETUP_AND_USAGE.md)
- [EMU-01 Execution Report & Blockers](docs/EMU01_EXECUTION_REPORT.md)
- [EMU-02 Implementation Plan](docs/EMU02_PLAN.md)
- [Licenses & Provenance Inventory](docs/LICENSES_AND_PROVENANCE.md)

## Safety & Distribution Rules

- Never commit or distribute proprietary firmware, flash dumps, or stock-derived tables (`.bin`, `.elf`, `.map`, `traces/` are gitignored).
- Never access physical oscilloscopes, programmers, or USB devices.
- Never claim physical validation from emulator results.
- Unsupported hardware accesses are reported explicitly; the emulator does not silently fabricate register values.
