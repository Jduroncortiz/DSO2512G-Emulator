# DSO2512G-EMU-05-R1 — Interactive Factory Oscilloscope & GUI Fix Report

**Date**: 2026-12-27  
**Branch**: `feature/emu-05-stock-firmware`  
**Base Checkpoint (preserved)**: `33c46ca` (`emu-05-stock-checkpoint`)  
**Status**: Ready for EMU-05-R1 technical review gate

> **Scope notice**: Software emulation only — no physical hardware access, no firmware modification, no remote push, and no claim of physical measurement or calibration accuracy.

---

## 1. Operator Launchers & Blocker Resolution

### Launchers
- `Launch_Factory_V205.bat`: Verifies local paths (overridable via gitignored `local\paths.bat`), verifies the 4 MiB recovery NOR image SHA-256, checks `.venv\Scripts\python.exe`, sets `PYTHONPATH=%~dp0src`, and launches the unmodified factory V2.0.5-III binary (`34ea72ac...`) with `--permissive-mmio --trace-level uart-only --signal sine --gui`.
- `Launch_Native_FWDEV03.bat`: Launches verified native `FW-DEV-03-R1+DEFECT-05` (`c7b2f30f...`) in the GUI.

### GUI Blocker Root Cause & Fix
The Operator reported `UNSUPPORTED_MMIO_WRITE` at `PC=0x8000341C` (3,514,647 insns, 486 MMIO, 0 LCD pixels) when launching with `--permissive-mmio --trace-level uart-only --gui`.

Investigation established:
1. **CLI → GUI dropped flags**: `src/dso_emu/__main__.py` only forwarded `initial_firmware`, `board_name`, and `nor_flash_path` to `launch_gui()`, dropping `--permissive-mmio`, `--trace-level`, `--signal`, and `--sha256`.
2. **Hardcoded `strict_mmio=True`**: `DebuggerApp.__init__()` in `src/dso_emu/gui/app.py` hardcoded `strict_mmio=True` and `trace_level="uart-only"`.
3. **Run / Reset / Continuous behaviour**: `DebuggerApp` does **not** recreate `EmulatorMachine` on Run, Reset, or Continuous mode. `machine.reset()` preserves `bus.strict_mmio`, loaded `nor_flash` contents/source, `tracer.trace_level`, and `signal_source`.
4. **Thread-safety fix**: `_worker()` in Continuous mode previously read `self.var_continuous.get()` from the background thread; it is now captured on the main thread before spawning the worker.
5. **Visibility**: `DebuggerApp` now displays `| MMIO: PERMISSIVE` (or `STRICT`) in the loaded-firmware banner.
6. **Regression test**: Added `tests/test_gui_cli_args.py` verifying CLI `--gui` flag forwarding and defaults.

### Exact GUI Verification Evidence
Reproduced the exact CLI→GUI launch path (`DebuggerApp` + Continuous worker) with unmodified factory V2.0.5-III + 4 MiB recovery NOR:
- Banner: `DSO2512G_stock_v2.0.5-III_body.bin (raw-bin, 648160 B) | SHA-256: 34ea72acf71454fb... | NOR: file:DSO2512G_V10.1.1-III_V2.0.5-III_RECOVERY_CANDIDATE_R1.bin (4194304 B) | MMIO: PERMISSIVE`
- `DebuggerApp.machine.reset()` preserved `strict_mmio=False` and NOR image source.
- Run result: `20,623,773` insns, `1,679,497` MMIO, `74,400 B` FPGA bursts, `384,000` LCD pixel writes, `8,432` non-black pixels, `5` frame updates, `display_on=True`, `sleep_out=True` (`171,793.9 insns/s` under GUI thread contention).
- Screenshot: `stock_v205_gui_fixed.png`.

---

## 2. Continuous Interactive GUI Mode
- Added **Continuous** checkbox (`var_continuous`, default `True`) in `src/dso_emu/gui/app.py`.
- Executes bounded internal chunks (`2,000,000` insns) until Pause or non-`STEP_LIMIT` stop.
- Retains the existing **Insns** budget debugger mode when unchecked.
- Periodic 200 ms LCD refresh updates the framebuffer only when `lcd.dirty` is set.

---

## 3. Factory V2.0.5-III Virtual GPIO Key Verification
Using the unmodified factory V2.0.5-III binary and real virtual GPIO shift-register scanning (`VirtualFrontPanel`, low byte first):

| Virtual Key | Observed Factory Action | Screenshot |
|---|---|---|
| `K15` | Toggles acquisition **`AUTO`** (green) ↔ **`STOP`** (red) | `stock_v205_r1_after_k15.png` |
| `K15` + `K02` | Resumes **`AUTO`**, then opens genuine factory tabbed menu (`CH1 \| Meas \| Trig \| Disp \| Aux \| Set`, `coup [DC\|AC] Prob [1X\|10X\|100X]`) | `stock_v205_r1_after_k02.png` |

---

## 4. Comparative Acquisition Summary

| Metric | Factory V2.0.5-III (Stock) | Native `FW-DEV-03-R1 + DEFECT-05` |
|---|---|---|
| Body size / SHA-256 | `648,160 B` / `34ea72ac...` | `117,456 B` / `c7b2f30f...` |
| Virtual input | `SineSignalSource` (shared model) | `SineSignalSource` (shared model) |
| FPGA burst length | `125,600 B` (25M insns run) | `7,200 B` |
| Reported frequency | `Frq: 167KHz` | `5000HZ~` (R1 metadata: `DEC=10, RATE_HZ=12500000, DT_PS=NA, DT_INF_PS=800000`) |
| Reported amplitude / Vpp | `AMP: 24.2V`, `MAX: 6.57V` (CH1 `5.00V/div`, CH2 `200mV/div`, `5.00us/div`) | `PP=25.6V`, `MEAN=DC=8.0V`, `RMS=12.08V`, `ACRMS=9.04V` |
| MMIO mode required | `--permissive-mmio` (4 unmapped blocks below) | Strict MMIO |

---

## 5. Factory V2.0.5-III Unmapped MMIO Register Audit (25M insns, 619 events)

| Base Address | Peripheral Block | Reads | Writes | Impact |
|---|---|---:|---:|---|
| `0x01C0A000` | `SD/MMC0` | 10 | 21 | Storage probe during init |
| `0x01C0C000` | `TCON0` | 9 | 41 | Display controller init (LCD still rendered via GPIO) |
| `0x01E60800` | `DEBE` | 3 | 279 | Display engine back-end init |
| `0x01E60C00` | `DEBE` | 0 | 256 | Display engine palette/table init |

All four blocks are recorded explicitly and remain unimplemented (requiring `--permissive-mmio` for stock V2.0.5-III).

---

## 6. Modified-Stock R8.1 Status
- **Status**: **Not executed in EMU-05-R1 (deferred cleanly)**.
- Local authoritative R8.1 candidate files were located read-only under `files_dso\development\candidates_r8_1\` (`G3_USB_CANDIDATE_R8...`, `gen3_append.bin`, `gen3_v205III.manifest...`, `apply_report.json`). Full execution and R8.1 USB path comparison can proceed as a focused follow-up task after this EMU-05-R1 review gate.

---

## 7. Automated Tests
- `pytest` (with `PYTHONPATH=src`): **26 passed** (including new `tests/test_gui_cli_args.py`).
- No proprietary binaries, private NOR images, or `traces/` files are tracked in Git.
