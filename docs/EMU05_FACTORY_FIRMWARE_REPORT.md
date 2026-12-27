# EMU-05 — Original Factory Firmware Execution Report (`V2.0.5-III`)

> **Not physically validated.** Executed the **unmodified, original factory DSO2512G V2.0.5-III application body** (`648,160 B`, SHA-256 `34ea72acf71454fb8a9170666cfd148e84dbccf53305fc79a118c25b59f6be9a`) locally with zero firmware patching. **No proprietary binaries are tracked or distributed.**

## Verified Local Resources (Read-Only)

| File | Size | SHA-256 |
|---|---|---|
| `DSO2512G_stock_v2.0.5-III_body.bin` | `648,160 B` | `34ea72acf71454fb8a9170666cfd148e84dbccf53305fc79a118c25b59f6be9a` |
| `DSO2512G_V10.1.1-III_V2.0.5-III_RECOVERY_CANDIDATE_R1.bin` | `4,194,304 B` | `e06b6928e7ec8e44493140ef13087ac76fdf079bf1660c778f61a9c15b234efb` |

## Hardware Blockers Resolved (Evidence-Based, Zero Firmware Patching)

1. **W25Q32JV SPI0 NOR Status Register (`RDSR1`/`RDSR2`/`RDSR3`)**:
   - Factory firmware polled `0x05` (`RDSR1`) and spun forever when `SpiNorFlashModel` returned `0xFF` (WIP/BUSY bit = 1).
   - Added `0x05 -> 0x00` (not busy), `0x35 -> 0x00`, and `0x15 -> 0x60` (operator-reported W25Q32JV value).
2. **LRADC Battery Voltage (`LRADC_DATA0` @ `0x01C2340C`)**:
   - Returning `0` rendered the genuine red low-battery shutdown popup (`stock_v205_factory_lcd.png`).
   - Updated to `0x32` (explicitly tagged `SIMPLIFIED`, nominal healthy battery ~3.9 V).

## Live Execution Summary (30M Instructions)

- **Speed**: `389,916.0 insns/s` (`76.94 s` wall clock, `2,370,847` MMIO events).
- **SPI0 NOR reads**: `3,091 B` (`0x00F000`, `0x2B1000`, `0x2B0000`, `0x2F2000`, `0x010000`, `0x010004`, `0x010404`).
- **FPGA SPI1 bursts**: **`125,600 B`** streamed from our virtual sine source.
- **LCD output**: `537,600` pixels, `8,501` non-black, `7` full frames, `disp_on=True`.
- **Rendered UI (`stock_v205_full_oscilloscope.png`)**: Iconic yellow sine wave, `AUTO`, `AC 10X`, `(1)`, `DC 10X`, green battery, `Frq: 167KHz`, `AMP: 980mV`, `MAX: 447mV`, `AMP: 24.2V`, `MAX: 6.57V`, `[1] 5.00V`, `[2] 200mV`, `[H] 5.00us`.

## Launch Command (Local Only)

```powershell
C:\GitHub\DSO2512G-Emulator\.venv\Scripts\python.exe -m dso_emu ^
  <local-DSO2512G_stock_v2.0.5-III_body.bin> ^
  --nor-flash <local-4MiB-nor-dump.bin> ^
  --permissive-mmio --trace-level uart-only --gui
```

*(Note: `--permissive-mmio` is currently used for unmodeled F1C100s `DEBE` init writes at `0x01E60800`; strict modeling of `DEBE`/`TCON` is left for a future pass.)*
