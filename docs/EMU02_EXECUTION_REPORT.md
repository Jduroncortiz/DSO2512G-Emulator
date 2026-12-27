# EMU-02 Execution, Performance & Limitations Report

> **Not physically validated.** All evidence comes from offline software emulation on Windows 11 x64 executing the unmodified R25-R1 ARM926EJ-S binary (`be175b31955efeea8025c774f6d10ee9dfbd61fd98f6a57218a668d1c598b80b`).

## Objective Status Summary

| Objective | Status | Evidence |
|---|---|---|
| **Principal**: Reach native firmware UI & render real firmware pixels | **ACHIEVED** | Full UI rendered on 320×240 framebuffer (`BOOT 0X077F`, `FPGA LINK OK`, `SET DEFAULT CAL STOCK DEFAULT`, `WAITING FOR TRIGGER`, 12×8 graticule, 8,635 non-black pixels, `disp_on=True`). |
| **Secondary**: Interactive virtual controls wired to emulated GPIO | **ACHIEVED (implementation)** | `VirtualFrontPanel` decodes 24-bit `PD17/PD18/PD19` shift chain and drives `PD11/PD12` rows + `PE11`; `ROWS IDLE` logged by live firmware; provisional `K02..K17` & `PE11` buttons exposed in Instrument View. |
| **Further**: First waveform via emulated FPGA acquisition path | **BLOCKED (documented)** | `V10FpgaModel` streams `SineSignalSource`/`DcSignalSource` through `0x8A` burst reads in unit tests, and firmware issues 455 FPGA transactions (`0x01`, `0x02`, `0x06`, `0x11`, `0x12`, `0x13`, `0x1A`), but stays at `WAITING FOR TRIGGER` (`burst_bytes=0`) because undocumented trigger-ready register semantics (`REG_0x12` read uninitialized) are not fabricated. |

## Measured Execution & Performance (Unmodified R25-R1)

| Run | Max Insns | Wall Time | Speed | MMIO Events | Trace Level | LCD State |
|---|---|---|---|---|---|---|
| EMU-01 baseline | 4,343,151 | ~38 s | ~114k insns/s | 50k cap (+dropped) | `full` | Halted at `USB_MUSB` (`0x01C13410`) |
| EMU-02 Run A | 10,000,000 | 32.13 s | **311,201 insns/s** | 575,639 (17,914/s) | `uart-only` | `cmds=289 px=141,698 non_black=6,799 disp=ON` |
| EMU-02 Run B | 25,000,000 | 77.57 s | **322,288 insns/s** | 1,143,070 (14,736/s) | `uart-only` | `cmds=769 px=165,252 non_black=8,635 frames=249` |

- **Virtual time vs wall-clock time**: Timer1 (`TMR1_CUR`) uses a deterministic `-300` tick/read decrement model; it is **not** calibrated to real 3 MHz wall-clock time.
- **GUI responsiveness**: Firmware runs on a background thread; LCD refreshes are coalesced to 200 ms intervals (`dirty` flag), never once per GPIO write.
- **Trace storage**: `--trace-level uart-only` avoids allocating/formatting millions of `MmioEvent` entries (nearly 3× faster than EMU-01 `full` tracing).

## Milestones Reached (`BOOT 0X077F`)

```text
MS CATCHUP 0x0000000F

DSO2512G V10 NATIVE R25 (NOT HARDWARE VALIDATED)
MS LCD
MS FPGA_XPORT
MS FPGA_LINK
FPGA LINK OK
MS USB
USB CDC READY (UNVALIDATED)
MS LOOP
MS ACQ_READY
ROWS IDLE
MS FE_READY
```

- **SPI0 NOR Flash**: Read 487 B from blank `0xFF` virtual W25Q32JV (`READ 0x2B1000` calibration, `READ 0x2B0000` settings) → firmware legitimately selected `SET DEFAULT CAL STOCK DEFAULT`.
- **Bonus real firmware finding**: The rendered 320×240 framebuffer visibly exposes two text overlaps in R25-R1's own UI layout (`RUN RUN F0 E...` vs `200US/DIV`, and `BOOT 0X077F` vs `FPGA LINK OK`).

## First Acquisition Blocker Identified

- Firmware writes `0x01`, `0x02`, `0x06`, `0x11`, `0x13`, `0x1A` and polls **`REG_0x12`** (logged explicitly as `UNINITIALIZED (0x00000000 flagged)`).
- Because the exact trigger/capture-complete bit layout of `0x12` is not yet fully established for V10 native acquisition, the emulator intentionally **does not** fabricate a fake trigger-ready value to force a waveform.

## Processor-Model Limitations (Unicorn Engine)

| Feature | Practical Dependence in R25-R1 | Unicorn 2.1.0 Behaviour |
|---|---|---|
| Address translation (MMU) | Low — `plat_mmu_table` builds a 1:1 flat identity map | CP15 writes execute cleanly, but **no hardware page-table walk** occurs |
| Memory access permissions | Low — flat RWX SDRAM map | Not enforced by Unicorn MMU |
| Cache coherency (I/D-cache) | Low — firmware uses no DMA | Not modeled |
| Interrupt delivery | None — R25-R1 masks IRQ/FIQ and polls | `INTC` stubbed; not needed for native polling |
| Exception vectors | Installed at `0x00000000` | Vectors written to low SRAM; Unicorn routes traps via `UC_HOOK_INTR` |
| Processor mode transitions | Used in `_start` (`UND/ABT/IRQ/FIQ/SVC`) | Supported via `msr cpsr_c` |

## Cross-Platform Status

- **Windows 11 x64**: Verified (`python 3.13.2`, `pytest 16/16`, full GUI + headless runs).
- **Linux**: Setup script (`setup_linux.sh`) and stdlib-only Tkinter/Unicorn stack maintained; **actual Linux runtime execution is unverified** on this Windows host (no Linux/WSL run executed in EMU-02).
