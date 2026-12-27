"""V10.1.1-III FPGA SPI1 slave register & acquisition model.

Protocol (S — stock V2.0.5-III `fpga_write_reg` 0x80015468 / `fpga_read_reg` 0x800153F4 /
`fpga_sample_read` 0x8000F7DC):
- Write: CS low, `[reg & 0x7F][v31..v24][v23..v16][v15..v8][v7..v0]` (big-endian 32-bit value), CS high.
- Read : CS low, `[reg | 0x80]`, then 4 bytes big-endian.
- Burst: `0x8A` (reg 0x0A | 0x80), then N bytes streaming from the attached `SignalSource`.

Unknown/unimplemented registers are logged explicitly and never silently fabricated.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from dso_emu.signals.sources import SignalSource, SineSignalSource

KNOWN_REGS: dict[int, tuple[str, str]] = {
    0x01: ("CMD_STROBE", "S"),
    0x02: ("CTRL_CMD", "S"),
    0x03: ("CAP_START_ADDR", "S"),
    0x05: ("TRIGGER_CFG", "I"),
    0x06: ("ARM_CTRL", "I"),
    0x07: ("TIMEBASE_DIV", "I"),
    0x0A: ("BURST_DATA", "S"),
    0x0F: ("STATUS", "S"),
    0x11: ("WAVE_DUTY_CTRL_TEST", "S"),
    0x13: ("LEVELS", "I"),
    0x16: ("PARAM_MINUS_1", "S"),
    0x1A: ("FRONTEND_CFG", "I"),
}


@dataclass
class V10FpgaModel:
    """Stateful SPI1 slave model for V10 big-endian FPGA register & burst acquisition protocol."""

    endianness: str = "big"
    signal_source: SignalSource = field(default_factory=SineSignalSource)
    regs: dict[int, int] = field(default_factory=dict)
    tx_frame: bytearray = field(default_factory=bytearray)
    rx_queue: bytearray = field(default_factory=bytearray)
    cs_asserted: bool = False
    burst_active: bool = False
    burst_cursor: int = 0
    burst_bytes_served: int = 0
    access_log: list[str] = field(default_factory=list)

    def reset(self) -> None:
        self.regs.clear()
        self.tx_frame.clear()
        self.rx_queue.clear()
        self.cs_asserted = False
        self.burst_active = False
        self.burst_cursor = 0
        self.burst_bytes_served = 0
        self.access_log.clear()

    def _log(self, msg: str) -> None:
        if len(self.access_log) < 2000:
            self.access_log.append(msg)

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

    def _commit_write_frame(self) -> None:
        if len(self.tx_frame) == 5 and (self.tx_frame[0] & 0x80) == 0:
            reg = self.tx_frame[0] & 0x7F
            val = int.from_bytes(self.tx_frame[1:5], byteorder=self.endianness)
            self.regs[reg] = val
            name, tag = KNOWN_REGS.get(reg, (f"REG_0x{reg:02X}", "UNIMPLEMENTED"))
            self._log(f"FPGA WRITE {name} (0x{reg:02X}) = 0x{val:08X} [{tag}]")

            if reg == 0x03:
                self.burst_cursor = val
            elif reg == 0x06:
                # ARM_CTRL bit 0: when armed, report ready status in reg 0x0F (SIMPLIFIED)
                if val & 0x1:
                    self.regs[0x0F] = self.regs.get(0x0F, 0) | 0x1
                    self._log("FPGA SIMPLIFIED: ARM asserted -> STATUS(0x0F) bit 0 set (ready)")

    def xfer_byte(self, tx_byte: int) -> int:
        if self.burst_active:
            # Stream deterministic samples through reg 0x0A burst port
            if not self.rx_queue:
                ch = 1 if (self.regs.get(0x02, 0) & 0x08) else 0
                try:
                    blk = self.signal_source.sample_block(ch, self.burst_cursor, 64)
                except NotImplementedError:
                    blk = bytes([128]) * 64
                self.rx_queue.extend(blk)
                self.burst_cursor += len(blk)
            self.burst_bytes_served += 1
            return self.rx_queue.pop(0)

        if self.rx_queue:
            return self.rx_queue.pop(0)

        self.tx_frame.append(tx_byte & 0xFF)
        if len(self.tx_frame) == 1 and (tx_byte & 0x80):
            reg = tx_byte & 0x7F
            if reg == 0x0A:
                self.burst_active = True
                self.burst_cursor = self.regs.get(0x03, 0)
                self._log(f"FPGA BURST START reg 0x0A @ addr=0x{self.burst_cursor:08X} [SIMPLIFIED]")
                return 0x00

            name, tag = KNOWN_REGS.get(reg, (f"REG_0x{reg:02X}", "UNIMPLEMENTED"))
            if reg in self.regs:
                val = self.regs[reg]
                self.rx_queue.extend(val.to_bytes(4, byteorder=self.endianness))
                self._log(f"FPGA READ  {name} (0x{reg:02X}) -> 0x{val:08X} [{tag}]")
            else:
                self._log(f"FPGA READ  {name} (0x{reg:02X}) -> UNINITIALIZED (0x00000000 flagged)")
                self.rx_queue.extend(b"\x00\x00\x00\x00")
        return 0x00
