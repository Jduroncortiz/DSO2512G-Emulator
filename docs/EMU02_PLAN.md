# Proposed EMU-02 Implementation Plan

EMU-01 proves genuine ARM926EJ-S firmware execution, MMIO tracing, UART2 output, and explicit unsupported-hardware reporting. EMU-02 builds toward interactive oscilloscope bring-up and automated regression testing.

## Milestones

1. **GPIO Bit-Bang LCD Decoder**
   - Decode PD0–PD7 data, PD8 `WR`, PD9 `RS`, PD10 `CS` transitions into a virtual 320×240 RGB565 framebuffer.
   - Render the live virtual screen inside the desktop debugger frontend.

2. **Read-Only SPI0 NOR Flash Model**
   - Attach an optional local/synthetic 4 MiB Winbond W25Q32JV image (`JEDEC ID` + read commands `0x03`, `0x0B`, `0x9F`, `0x90`, `0xAB`).
   - Enable `nor_ro_init()` and settings/calibration load paths without touching physical flash.

3. **Front-Panel Input & Shift-Chain Model**
   - Model PD17–PD19 24-bit serial shift register, PD11/PD12 matrix rows, and PE11 modifier key.
   - Add clickable virtual key buttons in the debugger UI.

4. **Virtual Signal Sources & FPGA Burst Samples**
   - Implement `SineSignalSource`, `SquareSignalSource`, `DcSignalSource`, and CSV playback under `src/dso_emu/signals/`.
   - Feed generated 8-bit ADC samples into `V10FpgaModel` register `0x0A` (`0x8A`) burst reads.

5. **MUSB USB Device Controller (Minimal Polled Model)**
   - Model the registers exercised by `usb_musb_init()` and `usb_musb_poll()` so the firmware advances past `USB_MUSB` without stalling or faulting.

6. **CP15 / MMU & Alternate Engine Evaluation**
   - Evaluate adding an optional QEMU (`qemu-system-arm`) or Renode backend behind `CpuEngine` if full hardware MMU page-table walking or IRQ-driven stock firmware execution is targeted.

7. **V9.14 Board Profile Bring-Up**
   - Populate `boards/v9_14_stub.py` with V9 pin mappings and little-endian FPGA SPI1 model once V10 EMU-02 milestones are verified.
