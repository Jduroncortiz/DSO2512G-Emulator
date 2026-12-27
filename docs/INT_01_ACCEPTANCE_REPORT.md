# DSO2512G-INT-01 — Integrated Operator Acceptance Report

> **Not physically validated.** All live runs executed the unmodified **SDK-01A-built FW-DEV-03 Standard binary** (`116,812 B`, SHA-256 `373f5c86ad515cf3cc19139a1fa926d9d950de6280bf2a67d5da5c48ca0d8409`, commit `9519bd34a1fb32dd1e523419b0d5283b7499b1c1`) on Windows 11 x64.

## Acceptance Criteria Summary (A–I)

| Criterion | Status | Evidence |
|---|---|---|
| **A.** SDK compilation & launch of native firmware | **ACHIEVED** | SDK-01A reproduced FW-DEV-03 Standard & DIAG bit-for-bit; emulator verified SHA-256 and booted unmodified. |
| **B.** Operator-visible native LCD interface | **ACHIEVED** | 320×240 RGB565 framebuffer decoded from real `PD0–PD10` bit-bang writes. All 4 FW-DEV-02/03 layout fixes verified (`RUN STOP`, `F1 E0`, `STK PP...` above `FPGA LINK OK`). |
| **C.** Actual GPIO-driven native application interaction | **ACHIEVED (`K15` RUN/STOP)** | Root cause fixed in `VirtualFrontPanel.pd_row_bits()`: `fe_shift_out()` shifts **low byte first**, placing the column byte in bits `[23:16]` (not `[7:0]`). Holding `K15` across Timer1 ticks (`>45,000`) emitted `ROW ACTIVE` → `ROWS IDLE` → **`KEY 0x0000000F`** and flipped the native LCD **`RUN RUN` → `RUN STOP`** with retained sine wave. |
| **D.** Two-channel acquisition | **ACHIEVED** | `DualChannelSignalLab` + 16 KiB coherent FPGA rings; `#WAV3,1` returned `MASK=3, CNT=3000, LEN=6000` (both CH1 & CH2). |
| **E.** Native mathematical channel visualization | **NOT RUN (live menu)** | `#MATH?` verified live (`CAP=1, CAPVALID=1`); selecting `MATH=ON` via native menu key sweep deferred to next interactive session. |
| **F.** Native FFT visualization | **NOT RUN (live menu)** | `#FFT?` verified live (`CAP=1, CAPVALID=1`); selecting `FFT=ON` via native menu key sweep deferred to next interactive session. |
| **G.** External TCP → MUSB → ARM firmware communication | **ACHIEVED** | Live `127.0.0.1:58293` TCP client served **12 requests** strictly through `TcpUsbBridge` → `VirtualUsbHost` → `0x01C13000` → FW-DEV-03 (`#STATUS`, `#SET?`, `#MEASX,A`, `#FREEZE`, `#WAV3,1`, `#UNFREEZE`, `#STOP`, `#TB,+`). |
| **H.** Complete waveform retrieval via external client | **ACHIEVED** | `#WAV3,1` (`12,235 chars`) decoded by `examples/usb_client_demo.py`: `{'ok': True, 'count': '3000', 'encoding': 'U8OFF128', 'len_bytes': 6000, 'min': 64, 'max': 192}`. |
| **I.** Retained capture & measurement after STOP | **ACHIEVED** | After both remote `#STOP` and real virtual GPIO `K15` (`0x0F`), waveform remained on LCD and `#MEASX,A`, `#MATH?`, `#FFT?` retained identical `ID=1, CAP=1, EPOCH=0, CAPVALID=1`. |

## Timing Reconciliation (`12.5 MHz` vs `DT_PS = 800,000 ps`)

Confirmed directly in `dso_proto.c:84` (`DT_PS = (tb_ns * 1e6) / g14`) and `FW_DEV_03_HANDOFF.md` §8:
- LCD displays undecimated FPGA ADC clock: **`12.5 MHz`**.
- Default read decimation parameter: **`param = 10`**.
- Effective exported sample rate: **`12.5 MHz / 10 = 1.25 MS/s` → `DT_PS = 800,000 ps`**.
- **Expected behaviour — not a firmware or emulator defect.**

## Defect Register

- **`DEFECT-03`** (FW-DEV-03): Top-right `RISE AU` slightly clipped at `x = 319`.
- **`DEFECT-04`** (FW-DEV-03): `#CUR?` emits duplicate key `NAVAIL=LIVE,NAVAIL=LIVE`.
- **`DEFECT-01`, `DEFECT-02`, `DEFECT-04-layout`**: **FIXED** and visually verified in `fwdev03_int01_k15_stop.png`.
