# Proposed EMU-05 Implementation Scope

EMU-04 achieved:
- Confirmed closed-form proof of `STK PP 25V / AVG 8V / RMS 12V` backed by **live microvolt-exact `#MEAS` and `#SET?` replies over virtual USB (`0x01C13000`)**.
- Real FIFO-backed `UsbMusbPeripheral` + `VirtualUsbHost` talking directly to unmodified R25-R1's own `usb_musb.c` / `dso_proto.c` stack.
- Reproducible JSON scenarios (`scenarios/*.json`).

Recommended priorities for **EMU-05**:

1. **Execute FW-DEV-02 Binary Live**
   - Once the built `v10_app.bin` (`104,536 B`, SHA-256 `b08f48c716fe59732ef829754f61882998900c44f297ccd051cd5330c15b0b8e`) is supplied locally, run side-by-side R25-R1 vs FW-DEV-02 screenshots, verify all 4 layout fixes, and compare live `#MEAS` vs `#MEASX` + `#CUR?` over virtual USB.
2. **USB Host Enumeration Polish & Local TCP Bridge**
   - Add a dedicated background TCP listener (`127.0.0.1`) and USB Command Console tab inside the Tkinter desktop app so operators can send `#VER`, `#STATUS`, `#MEAS`, `#WAV3,1` interactively without kernel drivers.
3. **Full Key Map Matrix Capture**
   - Complete the full `K02..K17` + `PE11` short/long/repeat sweep with LCD screenshots before/after each press to confirm provisional key IDs against observed actions (menu, V/div, s/div, RUN/STOP, SINGLE, trigger, zoom, AUTO).
4. **Native GUI Signal Lab Panel**
   - Expose independent CH1/CH2 waveform, frequency, Vpp, offset, phase, duty cycle, noise, and CSV replay controls directly inside the Instrument View.
5. **Cross-Platform Linux Verification**
   - Execute `setup_linux.sh`, `pytest`, headless sine capture, and virtual USB probe on Linux or WSL2.
