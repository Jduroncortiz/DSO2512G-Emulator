# Native Firmware UI Defect Reports (For Claude / FW-DEV-01)

Generated from **unmodified R25-R1 Standard** (`v10_app.bin`, SHA-256 `be175b31955efeea8025c774f6d10ee9dfbd61fd98f6a57218a668d1c598b80b`) executing under `DSO2512G-Emulator` (`feature/emu-03-functional-acquisition`).

The virtual LCD controller (`src/dso_emu/display/lcd_controller.py`) was cross-checked directly against `board_lcd.c` (`0x2A`/`0x2B`/`0x2C` window + RGB565 writes); these overlaps are **genuine firmware-issued pixel writes**, not decoder artifacts.

---

## DEFECT-01: Top status bar text overlap (`RUN F1 E...` vs `200US/DIV` / `SEL CH1`)

- **Firmware**: R25-R1 Standard (`be175b31955efeea8025c774f6d10ee9dfbd61fd98f6a57218a668d1c598b80b`)
- **Screen region**: Top header, approximately `y = 0..16`, `x = 120..319`
- **Observed**: The larger white status string (`RUN RUN F1 E...` / `RUN RUN F0 E...`) collides with the cyan timebase string (`200US/DIV 12.5MHZ`) and the white mode strip (`SEL CH1 TRG CH1 AUTO RISE AU`). Also, `AU` is slightly clipped at the right edge (`x = 319`).
- **Evidence**: Captured in both EMU-02 (`r25_r1_emu02_lcd_25m.png`) and EMU-03 (`r25_r1_emu03_sine_waveform.png`).
- **Reproduction**: Boot unmodified R25-R1 with blank SPI0 NOR flash and default settings for ≥10M instructions (~1–2 frames).
- **Suspected area**: `app_view_draw` / top status bar text placement in `v10_firmware/targets/v10_app/`.

## DEFECT-02: Bottom measurement strip overlaps `FPGA LINK OK` footer

- **Firmware**: R25-R1 Standard (`be175b31955efeea8025c774f6d10ee9dfbd61fd98f6a57218a668d1c598b80b`)
- **Screen region**: Bottom strip, approximately `y = 220..239`, `x = 0..240`
- **Observed**:
  - Before first trigger (`r25_r1_emu02_lcd_25m.png`): `BOOT 0X077F` overlaps `FPGA LINK OK`.
  - After first sine acquisition (`r25_r1_emu03_sine_waveform.png`): `STK PP 25V AVG 8V RMS 12V TOP/BASE N/A` overlaps `FPGA LINK OK  NOT HW VALIDATED`.
- **Reproduction**: Boot unmodified R25-R1 into the main loop and supply any deterministic sine wave through SPI1 `0x8A`.
- **Suspected area**: `app_view_draw` footer row `y` coordinate overlapping the status/measurement lines written by `targets/v10_app/main.c`.

## DEFECT-03: Right-edge clipping of `AUTO` trigger indicator (`AU`)

- **Screen region**: Top header, `x = 300..319`, `y = 8..16`
- **Observed**: `RISE AU` truncates the trailing `TO` at the 320-pixel screen boundary.
- **Note**: Emulator makes **no** modifications to native firmware; reported for FW-DEV-01 review only.
