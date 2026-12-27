# EMU-04-R2 Technical Handoff Report — FW-DEV-03 Live Verification

> **Not physically validated.** All evidence was captured offline on Windows 11 x64 executing the **unmodified SDK-01A-built FW-DEV-03 Standard binary** (`v10_app.bin`, `116,812 B`, SHA-256 `373f5c86ad515cf3cc19139a1fa926d9d950de6280bf2a67d5da5c48ca0d8409`, commit `9519bd34a1fb32dd1e523419b0d5283b7499b1c1`).

## Acceptance Criteria Status

| Objective | Status | Evidence |
|---|---|---|
| Boot & verify FW-DEV-03 Standard & DIAG | **ACHIEVED** | Both hashes matched bit-for-bit (`373f5c86...`, `e4b7a7c4...`). Standard booted to `BOOT=2047` (`0x07FF`), acquired sine wave (`SIG_MINMAX=0xC040`, `burst_bytes=7,200`, `trigpos=1124`), rendered `7,419` non-black pixels (`948` frames, `disp_on=True`). |
| Verify FW-DEV-02/03 layout fix (`DEFECT-01`) | **ACHIEVED** | Top header `RUN RUN` cleanly separated from `200US/DIV 12.5MHZ` and `SEL CH1 TRG CH1 AUTO RISE AU` (`fwdev03_emu04_r2_sine.png`). `DEFECT-03` (`RISE AU` right-edge clip) remains visible at `x=319`. |
| Complete USB waveform retrieval (`#WAV3,1`, `#FREEZE`, `#UNFREEZE`) | **ACHIEVED** | Strictly via `0x01C13000` MUSB registers: `#FREEZE -> #OK`, `#WAV3,1 -> CNT=3000, LEN=6000, MASK=3, ENC=U8OFF128, STATE=LIVE, CAP=1, DT_PS=800000`, decoded **`min=64, max=192`** (exact match to `128 ± 64` sine wave!), `#UNFREEZE -> #OK`. |
| FW-DEV-03 DSP USB queries (`#MEASX`, `#MATH?`, `#FFT?`, `#CUR?`) | **ACHIEVED** | `#MEASX,A`: `MIN=-480000, MAX=2080000, PP=2560000, MEAN=800000, DC=800000, RMS=1207830, ACRMS=904375`. `#MATH?` & `#FFT?`: `CAP=1, CAPVALID=1`. **New defect found**: `#CUR?` emits duplicate `NAVAIL=LIVE,NAVAIL=LIVE`! |
| Remote settings & RUN→STOP retained capture | **ACHIEVED** | `#STOP -> #OK` flipped `#STATUS` `RUN=1 -> RUN=0` while `#MEASX,A`, `#MATH?`, `#FFT?` retained identical `ID=1, CAP=1, EPOCH=0, CAPVALID=1`! `#RUN -> #OK` resumed acquisition. |
| Virtual GPIO `K15` (`0x0F` RUN/STOP) | **PARTIALLY ACHIEVED** | `K15` asserted across 5M instructions drove `ROW ACTIVE` on UART2; completing the full `kp_step()` `15 ms` release cycle across the heavy LCD redraw loop requires a longer virtual-time hold scheduler in EMU-05. |

## Live FW-DEV-03 USB CDC Transcript (via `0x01C13000`)

```text
#STATUS  -> #OK,STATUS,PHASE=RUN,RUN=1,FE=1,ERR=0,FRAMES=1,FAULTS=0,SNAP=1,FROZEN=0,ROLL=0,LINK=1,BAT=0,BATLOW=0,AUTOOFF=0,BOOT=2047,KEYLAST=0,PWRKEY_SHORT=0,PWRKEY_LONG=0,SHUTDOWN_REQ=0,SHUTDOWN_EXEC=0
#MEASX,A -> #OK,MEASX,A,ID=1,CAP=1,EPOCH=0,N=3000,REPR=U8OFF128,BASIS=RAW,SRC=NATIVE,UNIT=UV,SCALE=NOMINAL,REF=ADC,PROBE_X=10,CAL=STOCKDEFAULT,CLIP=0,CLIP_LO=0,CLIP_HI=0,MIN=-480000,MAX=2080000,PP=2560000,MEAN=800000,DC=800000,RMS=1207830,ACRMS=904375,...
#MATH?   -> #OK,MATH,EN=0,OP=ADD,UNIT=UV,STATUS=OFF,CAP=1,CAPVALID=1,SCALE_IDX=0,PER_DIV=1000,POS_HALFDIV=0,RESULT=NA,BASIS=RAW,REF=TIP,TIMING=NOMINAL,SCALE=NOMINAL,ENVELOPE=NEVER
#FFT?    -> #OK,FFT,EN=0,CH=A,SIZE=256,WIN=RECT,DC=KEEP,STATUS=OFF,CAP=1,CAPVALID=1,RESULT=NA,BASIS=RAW,AMP=NOMINAL,CAL=NONE,WINDOW_GAIN=CORRECTED,ENVELOPE=NEVER
#CUR?    -> #OK,CUR,VIS=OFF,CH=A,SEL=V1,V1=160,V2=96,T1=100,T2=200,NAVAIL=LIVE,NAVAIL=LIVE,NAV=0,SPOS_PS=0,...
#FREEZE  -> #OK
#WAV3,1  -> #OK,WAV3,1,ENC=U8OFF128,MASK=3,CNT=3000,LEN=6000,RUN=1,MODE=1,REF=1,EXP=1,LIVE=1,CAP=1,SRC=SAMPLES,STATE=LIVE,AGE=0,TBIDX=16,TB_NS=200000,VDIV_A_UV=500000,VDIV_B_UV=500000,TRIG=0/0/0/0,CAL=STOCKDEFAULT,TIMING=NOMINAL,DT_PS=800000,DATA=... (decoded: min=64, max=192)
#UNFREEZE-> #OK
#STOP    -> #OK  (followed by #STATUS -> RUN=0; #MEASX/#MATH?/#FFT? retain CAP=1, CAPVALID=1!)
#RUN     -> #OK
```

## Defect Reported for FW-DEV-04

- **`DEFECT-04` (`#CUR?` duplicate key)**: FW-DEV-03 emits `NAVAIL=LIVE,NAVAIL=LIVE` twice in `#CUR?` replies.
- **`DEFECT-03` (still present)**: Top-right `RISE AU` slightly clipped at `x=319`.
