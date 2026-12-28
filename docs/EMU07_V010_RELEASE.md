# DSO2512G-Emulator v0.1.0-rc1 — Release & Maintenance Handoff

**Date**: 2026-12-28  
**Branch**: `feature/emu-07-v010-stabilization`  
**Tag**: `v0.1.0-rc1`  
**Base Checkpoint (published)**: `9b98bf5` (`emu-06-checkpoint`)  
**Status**: Ready for EMU-07 stable-release review gate → **maintenance mode**

> **Boundaries**: Software emulation only — no physical hardware access, no firmware modification, no tracked proprietary binaries/paths/traces, and no claim of physical measurement or calibration accuracy.

---

## 1. Installation & Launch (Windows & Linux)

### Supported Versions
- Python `>=3.10` (verified on Windows Python `3.13`)
- `unicorn==2.1.1`, `capstone==5.0.3`, `pyelftools==0.31`, `pytest>=8.0`

### Windows Setup & Launch
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```
Double-click launchers (automatically configure `PYTHONPATH` and verify `.venv`):
- `Launch_Factory_V205.bat` — launches unmodified factory V2.0.5-III + 4 MiB recovery NOR (`--permissive-mmio --trace-level uart-only --signal sine --gui`).
- `Launch_Native_FWDEV03.bat` — launches verified native `FW-DEV-03-R1+DEFECT-05` (`--trace-level uart-only --signal sine --gui`).
- Optional gitignored `local\profiles.json` populates the in-GUI profile selector across Factory V2.0.5-III, Modified-Stock R8.1, and Native `FW-DEV-03-R1+DEFECT-05`.

### Linux Setup & Launch (setup provided; runtime unverified on Windows host)
```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -e ".[dev]"
./launch_emulator.sh
```

---

## 2. INTC-to-ARM IRQ Delivery & Modified-Stock R8.1 USB Status

### Implemented Infrastructure
- **`src/dso_emu/soc/intc.py` (`IntcPeripheral`)**: Models F1C100s INTC at `0x01C20400` (`VECTOR`, `BASE_ADDR`, `NMI_CTRL`, `PEND0/1` W1C, `EN0/1`, `MASK0/1`, `RESP0/1`, `FF0/1`, `PRIO0..3`). Undocumented offsets still fault strictly.
- **`src/dso_emu/soc/usb_musb.py` & `f1c100s.py`**: `UsbMusbPeripheral` asserts/clears `IRQ_USB_OTG = 26` on `INTC` whenever enabled `INTRTX` / `INTRRX` / `INTRUSB` bits change.
- **`src/dso_emu/cpu/unicorn_arm.py`**: Genuine `CPSR.I`-gated ARM IRQ delivery — only vectors to `0x00000018` (saving `SPSR_irq`, banked `LR_irq = PC + 4`, switching to mode `0x12 | I=1`) when **both** `INTC` reports an enabled unmasked pending IRQ **and** the firmware itself cleared `CPSR.I` (bit 7). Never forces IRQs enabled or calls firmware handlers directly.

### R8.1 Live Probe Findings (Bounded Effort)
Probing unmodified frozen R8.1 (`658,592 B`, `033aa815...`) at 25M instructions:
- Genuine factory UI renders cleanly (`r8_1_boot_lcd.png`).
- Real ARM vector table **is** installed at `0x00000000` (`dafcffea 18f09fe5 ... 00000080`).
- However, at idle boot outside the modal USB screen:
  - `CPSR = 0x800000d3` (`I`-bit masked = `True`)
  - `INTC`: `en0 = 0x00000000`, `mask0 = 0x00000000`, `pend0 = 0x00000000`, `delivered = 0`
  - `MUSB`: `softconn = False`, `power = 0x00`, `intrusbe = 0x00`
- **Status**: **Partially achieved / honestly bounded.** Modal USB-screen entry and live R8.1 CDC exchange (`#VER`, `#CAPS`, `#STATUS`, `#MODE,LIVE`) remain deferred as a targeted reconstruction follow-up rather than forcing IRQs enabled or bypassing stock USB-screen entry.

---

## 3. Firmware Reconstruction Support (`src/dso_emu/debug/reconstruct.py`)
Reuses existing emulator/debugger primitives with zero IDE bloat:
- `FunctionCallTracer`: Bounded entry/exit recorder attached to `UnicornArmEngine.function_tracer`.
- `ReplaySignalSource`: Deterministic raw 8-bit ADC buffer replay for identical original vs reconstructed runs.
- `dump_memory_region(machine, addr, size, out_path)`: Raw RAM dump + JSON metadata sidecar.
- `compare_framebuffers(rgb_a, rgb_b)`: Exact pixel diff count, ratio, and bounding box.
- `compare_function_runs(original, reconstructed)`: Concise scalar/register/buffer diff summary.

---

## 4. Release Qualification Matrix (v0.1.0-rc1)

| Area | Status | Evidence |
|---|---|---|
| Factory V2.0.5-III startup & genuine LCD | **PASS** | `stock_v205_gui_fixed.png` (GUI Continuous worker, `MMIO: PERMISSIVE`) |
| Factory menu & acquisition interaction | **PASS** | `K02` MENU, `K03` STOP\*, `K05` CH1/CH2, `K08` GEN, `K09` EXIT/OK, `K11` AUTO, `K15` RUN/STOP |
| Modified-stock R8.1 startup & UI | **PASS** | `r8_1_boot_lcd.png` (`25M` insns, `281,753 insns/s`, `display_on=True`) |
| Modified-stock R8.1 USB CDC exchange | **BOUNDED** | Infrastructure complete; live modal USB entry + IRQ unmasking deferred |
| Native `FW-DEV-03-R1+DEFECT-05` startup, acq & USB | **PASS** | Earlier verified checkpoints (`0d06342`, strict MMIO, live TCP `#WAV3,1`) |
| Independent CH1/CH2 live signals | **PASS** | `DualChannelSignalLab` + GUI **Apply Live** hot-swap + `enabled` flag |
| GUI CLI option propagation & Continuous mode | **PASS** | `tests/test_gui_cli_args.py` + verified `MMIO: PERMISSIVE` banner |
| Reconstruction comparison tools | **PASS** | `tests/test_emu07_features.py` |
| Automated unit test suite | **PASS** | `pytest` **35/35 passed in 1.95s** |
| Linux runtime execution | **UNVERIFIED** | Launcher `launch_emulator.sh` provided; verified on Windows only |

---

## 5. Known Limitations & Unmodeled Peripherals
1. **Unmodeled blocks requiring `--permissive-mmio` for stock V2.0.5-III / R8.1**: `SD/MMC0` (`0x01C0A000`), `TCON0` (`0x01C0C000`), `DEBE` (`0x01E60800`, `0x01E60C00`).
2. **Provisional front-panel keys**: `K04, K06, K07, K10, K12–K14, K16–K17` remain explicitly labelled `(prov)`.
3. **Virtual analog front-end**: Inputs are quantized 8-bit ADC codes `[0..255]` (`128` = center), not calibrated physical voltages.
4. **Maintenance mode**: After accepting `v0.1.0-rc1`, emulator updates should respond strictly to concrete firmware-reconstruction blockers (no V9.x emulation or cycle-accurate modelling).
