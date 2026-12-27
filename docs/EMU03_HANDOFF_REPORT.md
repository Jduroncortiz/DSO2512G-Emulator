# EMU-03 Technical Handoff Report

> **Not physically validated.** All evidence was produced on Windows 11 x64 running the **unmodified R25-R1 Standard ARM926EJ-S binary** (`be175b31955efeea8025c774f6d10ee9dfbd61fd98f6a57218a668d1c598b80b`).

## Acceptance Criteria Status

| Objective | Status | Evidence |
|---|---|---|
| **Principal**: Unmodified firmware completes acquisition & renders waveform via emulated FPGA | **ACHIEVED** | Both **sine** (`SIG_MINMAX=0xC040`, `burst_bytes=7200`, `RAW MIN -64 MAX 64 SUM 0 PP 128 F 5000HZ? D 50?`, `STK PP 25V AVG 8V RMS 12V`) and **DC** (`SIG_MINMAX=0xA0A0`, `burst_bytes=7200`, `RAW MIN 32 MAX 32 SUM 96000 PP 0`, `STK PP 0MV AVG 14V RMS 14V`) rendered directly to the 320×240 virtual LCD framebuffer. |
| **Secondary**: Independent configurable CH1/CH2 signal lab | **ACHIEVED** | `DualChannelSignalLab` supports `dc`, `sine`, `square`, `triangle`, `sawtooth`, `pulse`, deterministic noise, explicit clipping `[0..255]`, and `CsvSignalSource`. |
| **Secondary**: Responsive desktop operation & launcher | **ACHIEVED** | Background execution thread, coalesced 200 ms LCD refresh, `launch_emulator.bat` Windows launcher. |
| **Secondary**: Measurable performance improvements | **ACHIEVED** | `~114k insns/s` (EMU-01 `full`) → `~336k insns/s` (EMU-03 DC 30M run, `uart-only`). |
| **Secondary**: Virtual GPIO button interaction | **PARTIALLY ACHIEVED** | Shift-chain/matrix GPIO (`PD11/12/17/18/19`, `PE11`) and `ROWS IDLE` verified in live firmware; automated end-to-end menu/Vdiv/tbase/SINGLE button sweep deferred to EMU-04. |

## Measured Execution Benchmarks (Unmodified R25-R1)

| Run | Signal | Insns | Wall Time | Speed | MMIO | FPGA Burst | LCD Frames |
|---|---|---|---|---|---|---|---|
| EMU-01 | n/a | 4,343,151 | ~38 s | ~114k/s | 50k cap | 0 B | Halted at USB |
| EMU-02 | sine | 25,000,000 | 77.57 s | 322,288/s | 1,143,070 | 0 B | 249 (`WAITING FOR TRIGGER`) |
| **EMU-03** | **sine** | **30,000,000** | 118.75 s | 252,626/s | 1,200,948 | **7,200 B** | **1,156 (smooth sine wave)** |
| **EMU-03** | **dc** | **30,000,000** | 89.37 s | **335,672/s** | 1,221,441 | **7,200 B** | **1,142 (flat DC line +32)** |

## Real Firmware Defects Reported for Claude (FW-DEV-01)

Documented in [`docs/FIRMWARE_DEFECT_REPORTS.md`](FIRMWARE_DEFECT_REPORTS.md):
- `DEFECT-01`: Top header `RUN F1 E...` overlaps `200US/DIV 12.5MHZ` and `SEL CH1 TRG CH1 AUTO RISE AU`.
- `DEFECT-02`: Bottom measurement strip (`STK PP...` / `BOOT 0X077F`) overlaps `FPGA LINK OK`.
- `DEFECT-03`: Right-edge clipping of `AUTO` (`RISE AU`).

## Cross-Platform Status

- **Windows 11 x64**: Verified (`pytest 20/20`, GUI + headless sine/DC waveform captures, `launch_emulator.bat`).
- **Linux**: **Unverified** on this Windows host (`setup_linux.sh` retained).
