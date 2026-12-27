# INT-01 — FW-DEV-03-R1 Live Verification Report

> **Not physically validated.** Executed unmodified **SDK-01-built FW-DEV-03-R1 Standard** (`117,332 B`, SHA-256 `6ee5c710b1a9534b043f4208439e537c83aee3b0c91dd962525e1feb5f58fced`, commit `2ef22a2`) on Windows 11 x64.

## Verified FW-DEV-03-R1 Fixes

| Check | Status | Live Evidence |
|---|---|---|
| Startup & acquisition | **ACHIEVED** | `BOOT=2047` (`0x07FF`), `SIG_MINMAX=0xC040`, `burst_bytes=7,200`, `trigpos=1124`. |
| **`DEFECT-03`** (top-right trigger header) | **FIXED & VERIFIED** | Full string `SEL CH1 TRG CH1 AUTO RISE AUTOLVL` visible with zero right-edge clipping (`fwdev03_r1_sine_header.png`). |
| **`DEFECT-04`** (duplicate `NAVAIL`) | **FIXED & VERIFIED** | `NAVAIL occurrences in #CUR?: 1` (`NAVAIL=LIVE,NAV=0,...`). |
| `#MATH?` timing status | **FIXED & VERIFIED** | Reports `TIMING=NA` explicitly when inactive/decimated. |
| `#WAV3,1` timing contract | **VERIFIED** | `TIMING=UNSCALED,DT_PS=NA,DEC=10,RATE_HZ=12500000,DT_INF_PS=800000`; `examples/usb_client_demo.py` decoded `min=64, max=192, len_bytes=6000, x_axis='sample_index'`. |
| Unchanged waveform payload | **VERIFIED** | `MASK=3, CNT=3000, LEN=6000, ENC=U8OFF128, min=64, max=192`. |
| `DEFECT-05` (`d0ab6a5`) | **PENDING SDK PUBLISH** | `C:\GitHub\DSO2512G-SDK\local\artifacts\published\fw-dev-03-r1-defect05` was not yet published when this run completed; ready for single-pass execution once published. |
| Tests (`pytest`) | **PASSED** | **24/24** passed in `0.70 s` (incl. legacy + R1 `decode_wav3` tests). |

## Complete Live `#WAV3,1` Metadata Header (FW-DEV-03-R1)

```text
#OK,WAV3,1,ENC=U8OFF128,MASK=3,CNT=3000,LEN=6000,RUN=1,MODE=1,REF=1,EXP=1,LIVE=1,CAP=1,SRC=SAMPLES,STATE=LIVE,AGE=0,TBIDX=16,TB_NS=200000,VDIV_A_UV=500000,VDIV_B_UV=500000,TRIG=0/0/0/0,CAL=STOCKDEFAULT,TIMING=UNSCALED,DT_PS=NA,DEC=10,RATE_HZ=12500000,DT_INF_PS=800000
```

## Preservation & Pending Gate

- Preserved `int-01-final-checkpoint` (`44be946`).
- Current checkpoint: tag **`int-01-r1-checkpoint`** on `feature/int-01-operator-ready`.
- Recoverable bundle: `traces\int-01-r1-checkpoint.bundle` (gitignored).
