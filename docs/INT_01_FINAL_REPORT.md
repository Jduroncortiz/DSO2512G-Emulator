# DSO2512G-INT-01 — Final Operator Acceptance Report

> **Not physically validated.** All live runs executed the unmodified **SDK-01A-built FW-DEV-03 Standard binary** (`116,812 B`, SHA-256 `373f5c86ad515cf3cc19139a1fa926d9d950de6280bf2a67d5da5c48ca0d8409`, commit `9519bd34a1fb32dd1e523419b0d5283b7499b1c1`) on Windows 11 x64.

## Acceptance Criteria Status (A–I)

| Criterion | Status | Evidence |
|---|---|---|
| **A.** SDK compilation & launch of native firmware | **ACHIEVED** | SDK-01A built Standard & DIAG bit-for-bit; emulator verified SHA-256 and booted unmodified. |
| **B.** Operator-visible native LCD interface | **ACHIEVED** | 320×240 RGB565 decoded from real `PD0–PD10` bit-bang writes. All 4 FW-DEV-02/03 layout fixes confirmed (`RUN STOP`, `F1 E0`, `STK PP...` above `FPGA LINK OK`). |
| **C.** Actual GPIO-driven native application interaction | **ACHIEVED** | Fixed `VirtualFrontPanel` low-byte-first shift order (`bits [23:16]`). Verified live: `K15` (`0x0F` RUN/STOP), `K02` (`0x02` menu open/close), `K17` (`0x11` menu up), `K16` (`0x10` menu down), `K06` (`0x06` value toggle/cycle), `K13` (`0x0D` timebase +1). Zero bypasses. |
| **D.** Two-channel acquisition | **ACHIEVED** | `DualChannelSignalLab` (CH1 sine + CH2 square) + 16 KiB coherent FPGA rings; `#WAV3,1` returned `MASK=3, CNT=3000, LEN=6000`. |
| **E.** Native mathematical channel menu & control | **PARTIALLY ACHIEVED** | Real GPIO navigated to `M OP` and cycled `ADD -> SUB12` (`?M OP A-B` rendered on LCD; `#MATH?` returned `OP=SUB12, CAP=1, CAPVALID=1`). Full `MATH=ON` trace overlay screenshot deferred (off-by-1 menu step in script). |
| **F.** Native FFT spectrum visualization | **ACHIEVED** | Real GPIO enabled `FFT ON` (`fwdev03_int01_fft_rect_256.png`): genuine green Q15 FFT spectrum, grey DC bin 0, red peak bin 1 marker, `PK BIN 1 (NO FREQ) 12V?`. `#FFT?` returned `EN=1,CH=A,SIZE=256,WIN=RECT,DC=KEEP,STATUS=OK,CAP=1,CAPVALID=1,RESULT_ID=1,CURRENT=1,N=256,PEAK_BIN=1,PEAK_AMP_Q8=16530,PEAK_AMP_UV=12914062,RUNS=1,FREQ=NA,TIM=UNSCALED`. |
| **G.** External TCP → MUSB → ARM firmware communication | **ACHIEVED** | Live `127.0.0.1:58293` TCP client served 12 requests through `TcpUsbBridge` → `VirtualUsbHost` → `0x01C13000` → FW-DEV-03 (`#STATUS`, `#SET?`, `#MEASX,A`, `#FREEZE`, `#WAV3,1`, `#UNFREEZE`, `#STOP`, `#TB,+`). |
| **H.** Complete waveform retrieval via external client | **ACHIEVED** | `#WAV3,1` (`12,235 chars`) decoded by `examples/usb_client_demo.py`: `count=3000, encoding=U8OFF128, len_bytes=6000, min=64, max=192`. |
| **I.** Retained capture & measurement after STOP | **ACHIEVED** | After both remote `#STOP` and real GPIO `K15` (`0x0F`), LCD kept waveform (`RUN STOP`) and `#MEASX,A`, `#MATH?`, `#FFT?` retained `ID=1, CAP=1, EPOCH=0, CAPVALID=1`. |

## Timing Evidence for Claude (`12.5 MHz` vs `DT_PS = 800,000 ps`)

| Field | Observed Runtime / Source | Notes |
|---|---|---|
| LCD displayed rate | `12.5 MHZ` | Source-derived undecimated FPGA clock (`s[0xD0]`) |
| `#WAV3,1` `CNT` | `3000` | Observed live |
| `#WAV3,1` `TBIDX` / `TB_NS` | `16` / `200000` | Observed live (`#SET?`) |
| `#WAV3,1` `DT_PS` | `800000` | Observed live (`1.25 MS/s` effective) |
| `#FFT?` `TIM` / `FREQ` | `UNSCALED` / `NA` | Observed live — confirms `rec.param > 1` (`param = 10` per `FW_DEV_03_HANDOFF.md` §8) |
| `dso_proto.c:84` formula | `(tb_ns * 1e6) / g14` | Matches `200000 * 1e6 / 250000 = 800000 ps` |

## SDK Handoff Summary

- **Repo**: `C:\GitHub\DSO2512G-Emulator`
- **Branch / Commit / Tag**: `feature/int-01-operator-ready` (see `git log -n 1` / tag `int-01-final-checkpoint`)
- **GUI Launch**: `launch_emulator.bat` or `.venv\Scripts\python.exe -m dso_emu <firmware.bin|.elf> --gui --signal sine --trace-level uart-only`
- **Recoverable Bundle**: `traces\int-01-final-checkpoint.bundle` (gitignored)

## Newly Observed Firmware Defects (Reported for Claude)

- **`DEFECT-03`**: Top-right `RISE AU` slightly clipped at `x = 319`.
- **`DEFECT-04`**: `#CUR?` emits duplicate `NAVAIL=LIVE,NAVAIL=LIVE`.
- **`DEFECT-05`**: Menu row `A PROBE` displays `0NS` (`B PROBE` also `0NS`) instead of `10X`, and menu selection glyph `>` renders as `?` (missing font glyph in stock font table).
- **`DEFECT-06`**: `LRADC DATA0 = 0` in blank emulation triggers `B0/16!` red low-battery indicator and `SHUTDOWN REQUEST (UNSUPPORTED: not executed)` (expected safe behaviour).
