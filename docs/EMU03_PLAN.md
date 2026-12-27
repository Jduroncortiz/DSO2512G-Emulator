# Recommended EMU-03 Implementation Scope

EMU-02 achieved full native R25-R1 application startup (`BOOT 0X077F`), genuine firmware-rendered 320×240 LCD graphics, provisional GPIO key controls, and read-only SPI0 NOR flash.

Recommended priorities for **EMU-03**:

1. **FPGA Trigger/Capture Handshake (`REG_0x12` & `acq_trig`)**
   - Trace the exact semantics of `REG_0x12` and trigger-arm/ready bits in `DSO2512G-Firmware` (`acq_trig.c`, `acq_session.c`) so the unmodified firmware advances from `WAITING FOR TRIGGER` to real `0x8A` burst reads and draws the first live emulated sine wave on the LCD.
2. **Interactive Key Mapping Verification**
   - Test pressing `K02..K17` and `PE11` through the live main loop, record the resulting UART2 `KEY 0x...` diagnostics and LCD menu changes, and map confirmed button labels cleanly.
3. **Optional Accelerated LCD Fast-Path (Explicitly Labelled)**
   - Measure speedup options for `lcd_fill_rect()` clears without patching firmware, keeping strict cycle-by-cycle GPIO decoding as the default mode.
4. **Linux Verification**
   - Run `setup_linux.sh`, `pytest`, headless CLI trace, and GUI check on a real Linux host or WSL2 instance.
5. **Expanded Signal Sources**
   - Add square wave, ramp, noise, and CSV waveform playback to `src/dso_emu/signals/`.
6. **Optional USB CDC Host Loopback**
   - Evaluate adding a minimal host-side EP0/bulk CDC loopback in `UsbMusbPeripheral` to test `#STATUS` / `#WAV2` / `#WAV3` protocol commands end-to-end against unmodified firmware.
