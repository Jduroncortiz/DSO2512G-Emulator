# DSO2512G-EMU-06 — Virtual Instrument Operation & Modified-Stock R8.1 Report

**Date**: 2026-12-27  
**Branch**: `feature/emu-06-virtual-instrument`  
**Base Checkpoint (published to private remote)**: `a658909` (`emu-05-r1-checkpoint`), `33c46ca` (`emu-05-stock-checkpoint`)  
**Status**: Ready for EMU-06 technical review gate

> **Scope notice**: Software emulation only — zero physical hardware access, zero modifications to original/frozen firmware binaries, zero tracked proprietary binaries or traces, and no claim of physical analog-front-end or calibration accuracy.

---

## 1. Instrument-Oriented Operation & Live Signal Generator
- **Firmware Profile Selector** (`src/dso_emu/profiles.py`): Loads operator-configured profiles from gitignored `local/profiles.json` (Factory V2.0.5-III, Modified-Stock R8.1, Native `FW-DEV-03-R1+DEFECT-05`), automatically switching firmware, NOR image, `strict_mmio`, `trace_level`, and default signal source.
- **Instrument View** (`src/dso_emu/gui/app.py`): Genuine firmware-rendered 320×240 LCD display (1×/2×/3× integer scaling), Continuous/Pause/Reset controls, Debugger tab preserved alongside, and confirmed vs provisional GPIO key labels.
- **Live Virtual Input Signal Generator** (`DualChannelSignalLab` in `src/dso_emu/signals/sources.py`):
  - Independent CH1 and CH2 controls: **Enable/Disable** (`enabled=False` outputs nominal center code `128`), Waveform (`dc`, `sine`, `square`, `triangle`, `sawtooth`, `pulse`), Frequency (`cycles_per_1000`), Amplitude (`vpp_codes`), DC Offset (`offset_codes`), and Relative Phase (`phase_deg`).
  - **Apply Live** hot-swaps `machine.fpga.signal_source` safely during Continuous execution without restarting the emulator.
  - Units are explicitly labelled as quantized 8-bit ADC codes `[0..255]` (`128` = nominal center), distinct from calibrated analog volts.

---

## 2. Empirical Factory V2.0.5-III Front-Panel Mapping (`K02..K17`)
Tested via real virtual GPIO shift-register scanning (`VirtualFrontPanel`, low-byte-first) on unmodified factory V2.0.5-III (`34ea72ac...`):

| Virtual Key | Observed Factory V2.0.5-III Action | Diff (`hdr / mid / bot`) | Evidence |
|---|---|---:|---|
| `K02` | **MENU** — opens factory tabbed menu (`CH1 \| Meas \| Trig \| Disp \| Aux \| Set`) | — | `stock_v205_r1_after_k02.png` |
| `K03` | **STOP*** — switched `AUTO` → `STOP` | `875 / 3866 / 0` | `emu06_key_K03.png` |
| `K05` | **CH1/CH2** — switched active badge `(1)` → `(2)` & drew CH2 trace | `402 / 242 / 0` | `emu06_key_K05.png` |
| `K08` | **GEN** — opened factory Signal Generator popup (`909.00 Hz / 90.0% / OFF`) | `194 / 17521 / 0` | `emu06_key_K08.png` |
| `K09` | **EXIT/OK** — closed Signal Generator popup | `0 / 17521 / 0` | `emu06_key_K09.png` |
| `K11` | **AUTO Setup** — displayed red `AUTO` banner, auto-scaled `[1] 2.00V`, `[2] 2.00V`, `[H] 20.0us`, recalculated `Frq: 50.0KHz`, `AMP: 9.80V / 9.70V` | `927 / 1669 / 1167` | `emu06_key_K11.png`, `emu06_key_K12.png` |
| `K15` | **RUN/STOP** — toggles `AUTO` ↔ `STOP` (also confirmed on native `FW-DEV-03`) | — | `stock_v205_r1_after_k15.png` |
| `K04, K06, K07, K10, K12–K14, K16–K17` | Remain explicitly labelled `(prov)` (context-dependent / pending menu-open sweep) | see log | — |

---

## 3. Modified-Stock R8.1 Execution & Virtual USB CDC Investigation
- **Artifact**: `G3_USB_CANDIDATE_R8_1_APP_IMAGE_NOT_VALIDATED.bin` (`658,592 B`, SHA-256 `033aa815bafd6924f9a089df3c14e5eedb47b7460b867003c104add901219c9c`, unmodified) with 4 MiB recovery NOR (`e06b6928...`).
- **Execution result**: Booted cleanly on the first attempt (`25,000,000` insns, `88.73 s`, `281,753 insns/s`, `91,400 B` FPGA bursts, `419,154` LCD pixel writes, `8,432` non-black pixels, `display_on=True`).
  - Screenshot: `r8_1_boot_lcd.png` (genuine factory UI preserved).
- **Virtual USB CDC probe (`VirtualUsbHost` → `UsbMusbPeripheral`)**:
  - After 25M idle boot instructions: `softconn=False`, `power=0x00`, `intrusbe=0x00`, `intrtxe=0x0000`, `intrrxe=0x0000`, `ep1_rxmaxp=0`, `ep1_txmaxp=0`.
  - Enumeration returned `False`; `#VER`, `#CAPS`, `#STATUS` returned `#TIMEOUT`.
- **Root cause established from `apply_report.json`**:
  - Unlike native `FW-DEV-03` (polled MUSB active at boot), R8.1 activates CDC inside the **stock modal USB screen** (`0x8001FDE4`, `0x8001FE3C`, `0x8001FDFC`, `0x8001FE10`), supports exiting to non-modal CDC (`#MODE,LIVE`), and relies on the **interrupt-driven USB ISR** (`0x80020524` bus reset, `0x800205C8` EP0 wMaxPacketSize, `0x80020698` RX ring push).
  - Because Unicorn runs with `CPSR=0xD3` (IRQs masked) and no INTC→CPU IRQ exception delivery, genuine R8.1 CDC command exchange is concretely blocked on both modal USB-screen entry and ARM IRQ delivery (proposed priority for EMU-07).

---

## 4. Comparative Acquisition Matrix (Shared `SineSignalSource`)

| Metric | Factory V2.0.5-III (Stock) | Modified-Stock R8.1 (Frozen) | Native `FW-DEV-03-R1+DEFECT-05` |
|---|---|---|---|
| Body size / SHA-256 | `648,160 B` / `34ea72ac...` | `658,592 B` / `033aa815...` | `117,456 B` / `c7b2f30f...` |
| Throughput (25M run) | `389,916 insns/s` | `281,753 insns/s` | ~`335,672 insns/s` |
| FPGA bursts | `125,600 B` | `91,400 B` | `7,200 B` |
| Post-AUTO readout | `Frq: 50.0KHz`, `AMP: 9.80V/9.70V`, `MAX: 4.55V/4.88V` | `0.00Hz` at 25M (booting into live UI) | `5000HZ~`, `PP=25.6V`, `MEAN=8.0V`, `RMS=12.08V`, `ACRMS=9.04V` |
| MMIO mode | `--permissive-mmio` (SD/MMC0, TCON0, DEBE) | `--permissive-mmio` (same 4 blocks) | Strict MMIO |
| USB CDC at idle boot | Disabled (`softconn=False`) | Disabled until modal USB screen + IRQ | Active (polled MUSB, live TCP `#WAV3,1`) |

---

## 5. Verification
- `pytest` (with `PYTHONPATH=src`): **29 passed** (`tests/test_emu06_features.py` + full existing suite).
- Zero proprietary binaries, private NOR images, or `traces/` files tracked in Git.
