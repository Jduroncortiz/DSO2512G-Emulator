# EMU-01 Actual Firmware Execution Report

> **Not physically validated.** All results below come from offline software emulation on Windows 11 x64. They prove genuine ARM instruction execution under the modeled F1C100s environment — they do **not** prove hardware behaviour on a physical DSO2512G unit.

## Test Configuration

| Item | Value |
|---|---|
| Engine | `unicorn-2.1.0 (arm926)` (installed from `unicorn==2.1.1` wheel) |
| Board profile | `v10.1.1-iii` (strict MMIO mode enabled) |
| Firmware (unmodified, local-only) | `v10_app.bin` (raw-bin, 95,884 B) and `v10_app.elf` (elf32-arm, 137,808 B) |
| `v10_app.bin` SHA-256 (verified vs `BUILD_MANIFEST.json`) | `be175b31955efeea8025c774f6d10ee9dfbd61fd98f6a57218a668d1c598b80b` |
| `v10_app.elf` SHA-256 | `8b360c5683d92a438e465ca09c12028fc7daa58d9853ac2fb58b4fe23fa031f4` |
| Entry point / CPSR | `0x80000000` / `0x000000D3` (SVC mode, IRQ & FIQ masked) |
| Firmware patching | **None** |

## Summary of Real Execution Runs

| Run | Firmware | Max Insns | Executed Insns | Stop Reason | Stop PC |
|---|---|---|---|---|---|
| 1 | `v10_app.bin` | 200,000 | 200,000 | `STEP_LIMIT` | `0x80001114` (LCD clear loop) |
| 2 | `v10_app.elf` | 200,000 | 200,000 | `STEP_LIMIT` | `0x80001114` (identical to `.bin`) |
| 3 | `v10_app.bin` | 2,000,000 | 2,000,000 | `STEP_LIMIT` | `0x80001104` (LCD clear loop) |
| 4 | `v10_app.bin` | 6,000,000 | **4,343,151** | **`UNSUPPORTED_MMIO_READ`** | `0x80000FBC` (`0x01C13410`, `USB_MUSB`) |

## Milestones Reached (Run 4 — Authentic UART2 Output)

```text
MS CATCHUP 0x0000000F

DSO2512G V10 NATIVE R25 (NOT HARDWARE VALIDATED)
MS LCD
MS FPGA_XPORT
MS FPGA_LINK
FPGA LINK OK
```

Decoded milestone sequence:
1. `BOOT_ENTRY` (`0x01`) — `_start` mode switches (`UND`, `ABT`, `IRQ`, `FIQ`, `SVC`), per-mode stacks, `mcr p15` (`SCTLR.V` clear), watchdog feed `0x14AF`, BSS clear.
2. `BOOT_CLOCK` (`0x02`) — `plat_clock_init()` completed (PLL_CPU lock bit 28 reported by **SIMPLIFIED** CCU model).
3. `BOOT_MMU` (`0x04`) — `plat_mmu_table()` built 16 KiB L1 table and `plat_mmu_enable()` issued CP15 writes without crashing Unicorn. *(Note: Unicorn does not perform full hardware MMU page-table walking; this milestone only verifies the CP15 write sequence executes cleanly.)*
4. `BOOT_MEM` (`0x08`) — exception vectors installed at `0x00000000`.
5. `UART2` console initialized (`PD13/PD14` alt 3, divisor written) and banner emitted.
6. `MS LCD` — 81-event LCD initialization and full 320×240 RGB565 black clear executed via `PIO.PD_DAT` bit-bang writes (`PD8`/`PD9` toggling).
7. `PWM1` — backlight initialized at 10 kHz, 50% duty.
8. `MS FPGA_XPORT` — SPI1 initialized (`0x01C06000`).
9. `MS FPGA_LINK` — V10 big-endian FPGA link check passed (`FPGA LINK OK`).
10. `SPI0 NOR` init, `plat_wdog_enable()`, `plat_lradc_init()`, `PD11/PD12` input configuration completed.

## Identified First Blocker

```text
Stopped  : UNSUPPORTED_MMIO_READ at PC=0x80000FBC after 4343151 insns
Detail   : UNSUPPORTED_READ at 0x01C13410 (4B) from PC=0x80000FBC:
           USB_MUSB.OFF_0x410: MUSB OTG controller not modeled in EMU-01 (planned EMU-02)
```

- **Cause**: `main()` reached `app_usb_init()` → `usb_musb_init()`, which reads the F1C100s USB PHY/controller register at `0x01C13410`.
- **EMU-01 behaviour**: `USB_MUSB` is explicitly stubbed as `UNIMPLEMENTED` (`UnsupportedPeripheralStub`). Strict mode halted execution rather than silently fabricating register values.
- **Note on local trace artifacts**: Full trace files were generated locally under `traces/` (gitignored so no proprietary instruction tails or derived data are ever committed).

## Secondary Observations for EMU-02

- **CP15 / MMU**: `plat_mmu_enable()` executes cleanly in Unicorn, but Unicorn does not emulate real MMU translation/faults.
- **LCD clear runtime**: Clearing 320×240 pixels via bit-banged GPIO dominates early instruction count (~4M instructions in Python MMIO callbacks, ~38 s wall-clock). Adding a fast-path PIO/LCD decoder in EMU-02 will both visualize the screen and optionally keep tracing lightweight.
- **SPI0 NOR Flash**: Currently returns `0xFF` (no flash image attached); attaching a local/synthetic 4 MiB flash model will exercise persistent settings/calibration loading.
