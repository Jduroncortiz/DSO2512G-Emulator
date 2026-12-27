# Proposed EMU-04 Implementation Scope

EMU-03 achieved the principal milestone: **genuine unmodified R25-R1 ARM926EJ-S firmware completes a full FPGA acquisition cycle and renders real waveforms + measurements directly to the 320×240 virtual LCD.**

Recommended priorities for **EMU-04**:

1. **Interactive Key Mapping & Regression Suite**
   - Drive automated virtual-button scenarios (`K02..K17`, `PE11` short/long/repeat) against live R25-R1 and FW-DEV-01 builds; capture before/after LCD screenshots verifying menu open/close, V/div, s/div, RUN/STOP, SINGLE, trigger level, and channel selection.
2. **UI Signal Lab Panel Integration**
   - Expose full independent CH1/CH2 controls (waveform, frequency, Vpp, offset, phase, duty cycle, noise, CSV replay) directly inside the Tkinter Instrument View alongside the live FPGA register inspector (`0x01`, `0x02`, `0x05`, `0x09`, `0x0F`, `0x11`, `0x12`).
3. **FW-DEV-01 Verification**
   - Run the emulator against FW-DEV-01 once built, verifying fixes for `DEFECT-01`, `DEFECT-02`, and `DEFECT-03`.
4. **Performance Optimization Pass (Measured)**
   - Profile Python MMIO callbacks and consider a C/Cython or fast-lookup `mmio_map` dispatch layer (no firmware patching or skipped instructions) to push emulation speed past 1M insns/s.
5. **Cross-Platform Linux Verification**
   - Execute `setup_linux.sh`, `pytest`, headless sine capture, and GUI launch on a real Linux or WSL2 environment.
6. **USB CDC Host Loopback**
   - Optional virtual serial bridge for testing `#STATUS`, `#WAV2`, and `#WAV3` protocol responses against unmodified firmware.
