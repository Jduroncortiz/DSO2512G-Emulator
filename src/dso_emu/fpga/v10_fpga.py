"""V10.1.1-III FPGA behavioural acquisition state machine (EMU-03).

Grounded in actual R25-R1 / stock V2.0.5-III register semantics from:
- `v10_firmware/shared_f1c100s/include/acq_ctrl.h`
- `v10_firmware/shared_f1c100s/src/acq_trig.c`
- `v10_firmware/shared_f1c100s/src/acq_session.c`
- `v10_firmware/shared_f1c100s/src/fpga_sample.c`

Register summary:
- `0x01` CMD_STROBE   [S]: 0x01=INIT, 0x02=REG2_A/STOP, 0x04=REG2_B, 0x08=SEL_CH_MINMAX,
                           0x10=LATCH (prep readout -> STATUS bit 1), 0x40=START (arm/capture),
                           0x80=FORCE_TRIG.
- `0x02` CTRL_CMD     [S]: bit4=ch_sel (0=CH1, 1=CH2 for 0x12), bit3=single, bit5=burst, bit7=toggle.
- `0x03` CAP_START    [S]: Ring-buffer start index for burst readout.
- `0x05` TRIGGER_CFG  [S/I]: bit17=slope (1=rising, 0=falling), bit16=src (0=CH1, 1=CH2),
                             [15:8]=hi, [7:0]=lo.
- `0x06` ARM_CTRL     [I]: bit0=arm.
- `0x08` WIN_B        [S]: Post-trigger window (+0x400).
- `0x09` TRIGPOS      [S]: Detected trigger index in the ring buffer.
- `0x0A` BURST_DATA   [S]: Sample readout port (`0x8A`), streams from captured ring buffer.
- `0x0B` DEPTH        [S]: Decimation/depth parameter.
- `0x0C` COUNT        [S]: Requested point count.
- `0x0E` WIN_A        [S]: Pre-trigger window (+0x400).
- `0x0F` STATUS       [S/I]: bit0=triggered/ready (`acq_trig_tick`), bit1=readout done (`wait_done`).
- `0x11` WAVE_DUTY    [S]: Link test word (`0x00123456`).
- `0x12` SIG_MINMAX   [S/R]: `(max_sample << 8) | min_sample` of channel selected by `reg2 bit 4`.
- `0x13` LEVELS       [I]: Front-end levels.
- `0x16` PARAM_MINUS1 [S]: Decimation parameter `param - 1`.
- `0x1A` FRONTEND_CFG [I]: Front-end configuration word.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from dso_emu.signals.sources import SignalSource, SineSignalSource

RING_SIZE = 16384  # virtual ADC capture ring buffer per channel (bytes)

KNOWN_REGS: dict[int, tuple[str, str]] = {
    0x01: ("CMD_STROBE", "S"),
    0x02: ("CTRL_CMD", "S"),
    0x03: ("CAP_START_ADDR", "S"),
    0x05: ("TRIGGER_CFG", "S/I"),
    0x06: ("ARM_CTRL", "I"),
    0x07: ("TIMEBASE_DIV", "I"),
    0x08: ("WIN_B", "S"),
    0x09: ("TRIGPOS", "S"),
    0x0A: ("BURST_DATA", "S"),
    0x0B: ("DEPTH", "S"),
    0x0C: ("COUNT", "S"),
    0x0E: ("WIN_A", "S"),
    0x0F: ("STATUS", "S/I"),
    0x11: ("WAVE_DUTY_CTRL_TEST", "S"),
    0x12: ("SIG_MINMAX", "S/R"),
    0x13: ("LEVELS", "I"),
    0x16: ("PARAM_MINUS_1", "S"),
    0x1A: ("FRONTEND_CFG", "I"),
}


@dataclass
class V10FpgaModel:
    """Stateful V10 FPGA behavioural acquisition model (big-endian SPI1 protocol)."""

    endianness: str = "big"
    signal_source: SignalSource = field(default_factory=SineSignalSource)
    regs: dict[int, int] = field(default_factory=dict)
    tx_frame: bytearray = field(default_factory=bytearray)
    rx_queue: bytearray = field(default_factory=bytearray)
    cs_asserted: bool = False
    burst_active: bool = False
    burst_cursor: int = 0
    burst_channel: int = 0
    burst_bytes_served: int = 0
    burst_count: int = 0
    state: str = "IDLE"  # IDLE | ARMED | TRIGGERED | DONE
    trig_count: int = 0
    capture_seq: int = 0
    _sample_cursor: int = 0
    ring_ch1: bytes = field(default_factory=lambda: bytes([128]) * RING_SIZE)
    ring_ch2: bytes = field(default_factory=lambda: bytes([128]) * RING_SIZE)
    access_log: list[str] = field(default_factory=list)

    def reset(self) -> None:
        self.regs.clear()
        self.tx_frame.clear()
        self.rx_queue.clear()
        self.cs_asserted = False
        self.burst_active = False
        self.burst_cursor = 0
        self.burst_channel = 0
        self.burst_bytes_served = 0
        self.burst_count = 0
        self.state = "IDLE"
        self.trig_count = 0
        self.capture_seq = 0
        self._sample_cursor = 0
        self.ring_ch1 = bytes([128]) * RING_SIZE
        self.ring_ch2 = bytes([128]) * RING_SIZE
        self.access_log.clear()

    def _log(self, msg: str) -> None:
        if len(self.access_log) < 2000:
            self.access_log.append(msg)

    def _refresh_rings(self) -> None:
        """Capture a fresh deterministic block from the virtual analog signal lab."""
        try:
            self.ring_ch1 = self.signal_source.sample_block(0, self._sample_cursor, RING_SIZE)
            self.ring_ch2 = self.signal_source.sample_block(1, self._sample_cursor, RING_SIZE)
        except NotImplementedError:
            self.ring_ch1 = bytes([128]) * RING_SIZE
            self.ring_ch2 = bytes([128]) * RING_SIZE
        self.capture_seq += 1
        # Advance cursor modestly so repeated captures feel live while staying deterministic
        self._sample_cursor = (self._sample_cursor + 37) % RING_SIZE
        self._update_sig_minmax()

    def _update_sig_minmax(self) -> None:
        """Compute REG 0x12 = (max << 8) | min for channel selected by reg2 bit 4."""
        sel_ch2 = bool(self.regs.get(0x02, 0) & 0x10)
        buf = self.ring_ch2 if sel_ch2 else self.ring_ch1
        # Inspect representative window (first 2000 samples)
        win = buf[:2000]
        lo = min(win)
        hi = max(win)
        self.regs[0x12] = ((hi & 0xFF) << 8) | (lo & 0xFF)

    def _find_trigger_index(self) -> int | None:
        """Search captured ring buffer for a trigger crossing matching REG 0x05."""
        trig_cfg = self.regs.get(0x05, 0)
        rising = bool(trig_cfg & (1 << 17))
        src_ch2 = bool(trig_cfg & (1 << 16))
        hi = (trig_cfg >> 8) & 0xFF
        lo = trig_cfg & 0xFF
        buf = self.ring_ch2 if src_ch2 else self.ring_ch1

        # Default start search offset leaves room for pre-trigger window
        search_start = 1024
        search_end = min(len(buf) - 1, 8192)
        if rising:
            armed_low = False
            for i in range(search_start, search_end):
                v = buf[i]
                if v <= lo:
                    armed_low = True
                elif armed_low and v >= hi:
                    return i
        else:
            armed_high = False
            for i in range(search_start, search_end):
                v = buf[i]
                if v >= hi:
                    armed_high = True
                elif armed_high and v <= lo:
                    return i
        return None

    def set_cs(self, asserted: bool) -> None:
        if asserted and not self.cs_asserted:
            self.tx_frame.clear()
            self.rx_queue.clear()
            self.burst_active = False
        elif not asserted and self.cs_asserted:
            if not self.burst_active:
                self._commit_write_frame()
            self.tx_frame.clear()
            self.rx_queue.clear()
            self.burst_active = False
        self.cs_asserted = asserted

    def _handle_cmd_strobe(self, cmd: int) -> None:
        if cmd == 0x01:  # INIT
            self.state = "IDLE"
            self.regs[0x0F] = 0
            self.regs[0x09] = 0
            self._refresh_rings()
        elif cmd == 0x02:  # REG2_A / STOP
            if self.state in ("ARMED", "TRIGGERED"):
                self.state = "IDLE"
                self.regs[0x0F] = self.regs.get(0x0F, 0) & ~0x01
        elif cmd == 0x08:  # Select channel for REG 0x12 min/max
            self._update_sig_minmax()
        elif cmd == 0x10:  # LATCH (setup_capture complete -> STATUS bit 1 set)
            self.regs[0x0F] = self.regs.get(0x0F, 0) | 0x02
            self.state = "DONE"
        elif cmd == 0x40:  # START capture
            self._refresh_rings()
            self.state = "ARMED"
            tpos = self._find_trigger_index()
            if tpos is not None:
                self.regs[0x09] = tpos
                self.regs[0x0F] = self.regs.get(0x0F, 0) | 0x01
                self.state = "TRIGGERED"
                self.trig_count += 1
                self._log(f"FPGA TRIGGER HIT @ idx={tpos} (reg5=0x{self.regs.get(0x05,0):06X})")
            else:
                self.regs[0x0F] = self.regs.get(0x0F, 0) & ~0x01
                self._log("FPGA ARMED (no crossing matched reg5 yet)")
        elif cmd == 0x80:  # FORCE trigger (AUTO timeout or roll mode)
            self._refresh_rings()
            self.regs[0x09] = 1024
            self.regs[0x0F] = self.regs.get(0x0F, 0) | 0x01
            self.state = "TRIGGERED"
            self.trig_count += 1
            self._log("FPGA FORCE TRIGGER -> idx=1024, STATUS.b0=1")

    def _commit_write_frame(self) -> None:
        if len(self.tx_frame) == 5 and (self.tx_frame[0] & 0x80) == 0:
            reg = self.tx_frame[0] & 0x7F
            val = int.from_bytes(self.tx_frame[1:5], byteorder=self.endianness)
            self.regs[reg] = val
            name, tag = KNOWN_REGS.get(reg, (f"REG_0x{reg:02X}", "UNIMPLEMENTED"))
            self._log(f"FPGA WRITE {name} (0x{reg:02X}) = 0x{val:08X} [{tag}]")

            if reg == 0x01:
                self._handle_cmd_strobe(val)
            elif reg == 0x03:
                self.burst_cursor = val
            elif reg == 0x02:
                self._update_sig_minmax()

    def xfer_byte(self, tx_byte: int) -> int:
        if self.burst_active:
            buf = self.ring_ch2 if self.burst_channel == 1 else self.ring_ch1
            if not self.rx_queue:
                start = self.burst_cursor % RING_SIZE
                chunk = bytearray(64)
                for i in range(64):
                    chunk[i] = buf[(start + i) % RING_SIZE]
                self.rx_queue.extend(chunk)
                self.burst_cursor = (start + 64) % RING_SIZE
            self.burst_bytes_served += 1
            return self.rx_queue.pop(0)

        if self.rx_queue:
            return self.rx_queue.pop(0)

        self.tx_frame.append(tx_byte & 0xFF)
        if len(self.tx_frame) == 1 and (tx_byte & 0x80):
            reg = tx_byte & 0x7F
            if reg == 0x0A:
                self.burst_active = True
                self.burst_count += 1
                self.burst_cursor = self.regs.get(0x03, 0) % RING_SIZE
                # Bit 3 of CTRL_CMD (0x02) signals single-channel CH1 vs CH2 readout
                ctrl2 = self.regs.get(0x02, 0)
                self.burst_channel = 0 if (ctrl2 & 0x08) else (1 if (ctrl2 & 0x10) else 0)
                self._log(
                    f"FPGA BURST #{self.burst_count} reg 0x0A ch={self.burst_channel + 1} @ addr={self.burst_cursor}"
                )
                return 0x00

            if reg == 0x12:
                self._update_sig_minmax()

            name, tag = KNOWN_REGS.get(reg, (f"REG_0x{reg:02X}", "UNIMPLEMENTED"))
            if reg in self.regs:
                val = self.regs[reg]
                self.rx_queue.extend(val.to_bytes(4, byteorder=self.endianness))
                self._log(f"FPGA READ  {name} (0x{reg:02X}) -> 0x{val:08X} [{tag}]")
            else:
                self._log(f"FPGA READ  {name} (0x{reg:02X}) -> UNINITIALIZED (0x00000000 flagged)")
                self.rx_queue.extend(b"\x00\x00\x00\x00")
        return 0x00

    def status_summary(self) -> dict[str, int | str]:
        return {
            "state": self.state,
            "capture_seq": self.capture_seq,
            "trig_count": self.trig_count,
            "burst_count": self.burst_count,
            "burst_bytes_served": self.burst_bytes_served,
            "status_reg_0x0f": f"0x{self.regs.get(0x0F, 0):08X}",
            "sig_minmax_0x12": f"0x{self.regs.get(0x12, 0):04X}",
            "trigpos_0x09": self.regs.get(0x09, 0),
        }
