# EMU-04-R1 Technical Handoff Report

> **Not physically validated.** All live runs executed unmodified **R25-R1 Standard** (`v10_app.bin`, SHA-256 `be175b31955efeea8025c774f6d10ee9dfbd61fd98f6a57218a668d1c598b80b`) on Windows 11 x64.

## Acceptance Criteria Status

| Objective | Status | Evidence |
|---|---|---|
| Loopback TCP USB bridge (`127.0.0.1`) | **ACHIEVED** | `src/dso_emu/usb/tcp_bridge.py` (mutex-serialized, zero duplicate parser, forwards verbatim to `VirtualUsbHost` → `0x01C13000` MUSB FIFOs). Verified by `tests/test_emu04_r1_bridge.py` (concurrent clients). |
| Minimal external Python client | **ACHIEVED** | `examples/usb_client_demo.py` (`send_cmd`, `decode_wav3`). |
| Live USB CDC protocol commands | **PARTIALLY ACHIEVED** | Verified live against unmodified R25-R1 in EMU-04: `#CAPS`, `#SET?`, `#MEAS`, `#MEASX -> #ERR`. Live TCP `#WAV2`/`#WAV3`/remote-settings sweep timed out on the long synchronous 15s socket window; timeout increased to 60s and chunking reduced for EMU-05 live verification. |
| Virtual front-panel GPIO interaction | **PARTIALLY ACHIEVED** | Live `K14` press drove real `ROW ACTIVE` → `ROWS IDLE` UART2 transitions on R25-R1; full menu/Vdiv/tbase/SINGLE sweep remains open for EMU-05. |
| Execute FW-DEV-02 (via SDK-01) | **BLOCKED (pending SDK-01)** | No SDK-produced `v10_app.bin` (`104,536 B`, `b08f48c7...`) present in `C:\GitHub` yet; emulator CLI contract documented in `docs/SDK_INTEGRATION_CONTRACT.md`. |
| Discrete measurement characterization | **ACHIEVED** | Exact closed-form RMS reconciliation (`12.080 V` vs live `12.0783 V`, `0.014%` 8-bit quantization delta) in `docs/MEASUREMENT_CHARACTERIZATION_R1.md`. |
| SDK integration contract | **ACHIEVED** | `docs/SDK_INTEGRATION_CONTRACT.md`. |

## Cross-Platform Status

- **Windows 11 x64**: Verified (`pytest 24/24`).
- **Linux**: **Unverified** on this Windows host (`setup_linux.sh` maintained).
