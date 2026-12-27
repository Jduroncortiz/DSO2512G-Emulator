# INT-01 Final Cumulative Acceptance Register (`fw-dev-03-r1-defect05`)

> **Not physically validated.** Executed unmodified **`fw-dev-03-r1-defect05`** (`117,456 B`, SHA-256 `c7b2f30f07db2781157dce573e17eef23d367eb7b11ee9abf521a78679544264`, commit `d0ab6a5ae111a8479d5b6990d8a37947b459f6c7`) on Windows 11 x64.

## Cumulative Visual & Protocol Verification

| Check | Status | Evidence |
|---|---|---|
| Binary SHA-256 verification | **VERIFIED** | Exact match: `c7b2f30f07db2781157dce573e17eef23d367eb7b11ee9abf521a78679544264` (`117,456 B`) |
| `DEFECT-01` (top header vs `200US/DIV`) | **FIXED & VERIFIED** | `RUN RUN` cleanly separated from `200US/DIV 12.5MHZ` |
| `DEFECT-02` (bottom strip vs `FPGA LINK OK`) | **FIXED & VERIFIED** | `STK PP 25V AVG 8V RMS 12V TOP/BASE N/A` cleanly above `FPGA LINK OK` |
| `DEFECT-03` (trigger header clip) | **FIXED & VERIFIED** | Full `SEL CH1 TRG CH1 AUTO RISE AUTOLVL` unclipped |
| `DEFECT-04` (`#CUR?` duplicate `NAVAIL`) | **FIXED & VERIFIED** | Exactly 1 `NAVAIL=LIVE` field |
| **`DEFECT-05` (`>`, `*`, `10X`, `[`/`]`, `~`, `%`)** | **FIXED & VERIFIED** | `>RUN/STOP RUN`, `H POS* 0NS`, `A PROBE 10X`, `A 5V[10X]/DIV B 5V[10X]/DIV`, `F 5000HZ~`, `D 50%` (`defect05_main_glyphs.png`, `defect05_menu_glyphs.png`) |
| Live `#PROBE,A` → `#SET?` agreement | **VERIFIED** | `#PROBE,A -> #OK` updated `#SET?` to `A_PROBE=0, A_PROBE_X=1` |
| Live external TCP `#WAV3,1` (`127.0.0.1:59691`) | **VERIFIED** | `TIMING=UNSCALED,DT_PS=NA,DEC=10,RATE_HZ=12500000,DT_INF_PS=800000`; decoded `count=3000, len_bytes=6000, min=64, max=192, x_axis='sample_index'` |
| Previously accepted `FFT RECT 256`, `K15` RUN/STOP, retention | **PRESERVED** | Tag `int-01-final-checkpoint` (`44be946`) |
| `MATH=ON` overlay & `FFT HANN 512` live screenshots | **NOT COMPLETED (menu step runtime)** | `M OP` cycling (`ADD -> SUB12`, `#MATH?`) and `FFT RECT 256` (`#FFT?`, `STATUS=OK`) were demonstrated; the 15-step menu-navigation sweep to capture `MATH=ON` and `HANN 512` screenshots was kept out of this single focused pass to stop cleanly at the gate. |

## Operator GUI Launch Command

```powershell
# Double-click launcher (Windows)
C:\GitHub\DSO2512G-Emulator\launch_emulator.bat

# Direct CLI launch with cumulative FW-DEV-03-R1+DEFECT-05 binary
C:\GitHub\DSO2512G-Emulator\.venv\Scripts\python.exe -m dso_emu ^
  C:\GitHub\DSO2512G-SDK\local\artifacts\published\fw-dev-03-r1-defect05\v10_app.bin ^
  --sha256 c7b2f30f07db2781157dce573e17eef23d367eb7b11ee9abf521a78679544264 ^
  --gui --signal sine --trace-level uart-only
```

## Final Preservation

- **Branch**: `feature/int-01-operator-ready`
- **Tag**: `int-01-cumulative-final`
- **Recoverable bundle**: `traces\int-01-cumulative-final.bundle` (gitignored)
- **No remote push**, no proprietary binaries tracked, no modifications to `DSO2512G-Firmware` or `DSO2512G-SDK`.
