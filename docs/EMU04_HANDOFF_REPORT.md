# EMU-04 Technical Handoff Report

> **Not physically validated.** All live runs executed unmodified **R25-R1 Standard** (`v10_app.bin`, SHA-256 `be175b31955efeea8025c774f6d10ee9dfbd61fd98f6a57218a668d1c598b80b`) on Windows 11 x64.

## Acceptance Criteria Status

| Objective | Status | Evidence |
|---|---|---|
| **Principal**: Actual firmware interaction via virtual GPIO controls | **PARTIALLY ACHIEVED** | Live `K14` press through `VirtualFrontPanel` (`PD11/PD12` + `PD17/PD18/PD19` shift chain) produced authentic `ROW ACTIVE` → `ROWS IDLE` UART2 transitions on unmodified R25-R1 with zero direct handler calls. Full `K02..K17` / menu / Vdiv / s/div / SINGLE sweep deferred to EMU-05 (longer hold cadence needed across LCD redraws). |
| **Principal**: Execute FW-DEV-02 binary & verify layout fixes | **BLOCKED (input missing)** | Only `fw-dev-02.bundle` (source bundle, SHA-256 `1af7af1353e048c5b46c61fda9427c6d1f6a99e23a4b619707c1bf475dc9205e`) was supplied locally; prebuilt `v10_app.bin` (`104,536 B`, SHA-256 `b08f48c7...`) is not present. Firmware repo was not modified or built. |
| **Secondary**: Genuine firmware USB communication via virtual MUSB | **ACHIEVED** | `UsbMusbPeripheral` (EP0/EP1 FIFO queues) + `VirtualUsbHost` exchanged real CDC commands strictly via `0x01C13000`: `#CAPS`, `#SET?`, `#MEAS`, and `#MEASX -> #ERR`. |
| **Secondary**: Measurement discrepancy investigation | **ACHIEVED** | Closed-form math + live `#SET?`/`#MEAS` confirmed `STK PP 25V`, `AVG 8V`, `RMS 12V` match `meas_stock.c` **to the microvolt** once default `A_POS = -40` (`-8 V`) is included (`docs/MEASUREMENT_INVESTIGATION.md`). |
| **Secondary**: Reproducible scenarios & usability | **ACHIEVED** | `src/dso_emu/scenarios.py` + `scenarios/*.json` (`sine_ch1_default`, `dc_ch1_plus32`, `dual_channel_sine_square`), `launch_emulator.bat`. |

## Live Virtual USB CDC Transcript (Unmodified R25-R1 via `0x01C13000`)

```text
CMD #CAPS  -> '#OK,CAPS,PROTO=2,FW=V10-NATIVE-R25,CMDS=VER|CAPS|STATUS|FREQ?|REC?|REC|AUTO?|SET?|MEAS|WAV2|WAV3|FREEZE|UNFREEZE|KEY|RUN|STOP|SINGLE|TB|CHSEL|CHMODE|RANGE|POS|CPL|TRIG|HPOS,...'
CMD #SET?  -> '#OK,SET,PHASE=RUN,RUN=1,MODE=1,CHMODE=1,SEL=0,TBIDX=16,TB_NS=200000,A_VIDX=9,A_VDIV_UV=500000,A_POS=-40,A_CPL=0,B_VIDX=9,B_VDIV_UV=500000,B_POS=-55,B_CPL=0,TRIG_SRC=0,TRIG_SWEEP=0,TRIG_SLOPE=0,TRIG_LVL=0,HPOS_PS=0,A_PROBE=1,B_PROBE=1,A_PROBE_X=10,B_PROBE_X=10,VDIV_REF=ADC'
CMD #MEAS  -> '#OK,MEAS,A,CAP=1,STATE=LIVE,ROLL=0,PARTIAL=0,SRC=STOCKENGINE,UNIT=UV,SCALE=NOMINAL,REF=ADC,PROBE_X=10,CAL=STOCKDEFAULT,VALID=1,PP=2554454,MAX=2079207,MIN=-475247,AVG=824742,RMS=1207830,TOP=NA,BASE=NA,TIMING=NOMINAL,FREQ_UHZ=5000000000,PER_PS=200000000,THI_PS=100000000,TLO_PS=100000000,DUTY_PM=500,PAIRS=11'
CMD #MEASX -> '#ERR'
```

## Cross-Platform Status

- **Windows 11 x64**: Verified (`pytest 22/22`, live virtual USB CDC, live GPIO `ROW ACTIVE`/`ROWS IDLE`).
- **Linux**: **Unverified** on this Windows host (`setup_linux.sh` retained).
