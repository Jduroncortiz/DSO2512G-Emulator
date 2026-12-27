"""V10.1.1-III FPGA SPI1 slave register model.

Protocol (S — stock V2.0.5-III `fpga_write_reg` 0x80015468 / `fpga_read_reg` 0x800153F4):
- Write: CS low, `[reg & 0x7F][v31..v24][v23..v16][v15..v8][v7..v0]` (big-endian 32-bit value), CS high.
- Read : CS low, `[reg | 0x80]`, then 4 bytes big-endian.
- Burst: `0x8A` (reg 0x0A | 0x80), then N bytes in 1000-byte blocks (not yet synthesized in EMU-01).

Unknown/unimplemented registers are recorded explicitly and NOT silently fabricated.
"""

from __future__ import annotations

from dataclasses import dataclass, field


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
}


@dataclass
class V10FpgaModel:
    """Minimal stateful SPI1 slave model for V10 big-endian FPGA protocol."""

    endianness: str = "big"
    regs: dict[int, int] = field(default_factory=dict)
    tx_frame: bytearray = field(default_factory=bytearray)
    rx_queue: bytearray = field(default_factory=bytearray)
    cs_asserted: bool = False
    access_log: list[str] = field(default_factory=list)

    def reset(self) -> None:
        self.regs.clear()
        self.tx_frame.clear()
        self.rx_queue.clear()
        self.cs_asserted = False
        self.access_log.clear()

    def set_cs(self, asserted: bool) -> None:
        if asserted and not self.cs_asserted:
            self.tx_frame.clear()
            self.rx_queue.clear()
        elif not asserted and self.cs_asserted:
            self._commit_write_frame()
            self.tx_frame.clear()
            self.rx_queue.clear()
        self.cs_asserted = asserted

    def _commit_write_frame(self) -> None:
        if len(self.tx_frame) == 5 and (self.tx_frame[0] & 0x80) == 0:
            reg = self.tx_frame[0] & 0x7F
            val = int.from_bytes(self.tx_frame[1:5], byteorder=self.endianness)
            self.regs[reg] = val
            name, tag = KNOWN_REGS.get(reg, (f"REG_0x{reg:02X}", "UNIMPLEMENTED"))
            self.access_log.append(f"FPGA WRITE {name} (0x{reg:02X}) = 0x{val:08X} [{tag}]")

    def xfer_byte(self, tx_byte: int) -> int:
        if self.rx_queue:
            return self.rx_queue.pop(0)

        self.tx_frame.append(tx_byte & 0xFF)
        if len(self.tx_frame) == 1 and (tx_byte & 0x80):
            reg = tx_byte & 0x7F
            name, tag = KNOWN_REGS.get(reg, (f"REG_0x{reg:02X}", "UNIMPLEMENTED"))
            if reg in self.regs:
                val = self.regs[reg]
                self.rx_queue.extend(val.to_bytes(4, byteorder=self.endianness))
                self.access_log.append(f"FPGA READ  {name} (0x{reg:02X}) -> 0x{val:08X} [{tag}]")
            else:
                self.access_log.append(
                    f"FPGA READ  {name} (0x{reg:02X}) -> UNINITIALIZED/UNSUPPORTED (returning 0x00000000 flagged)"
                )
                self.rx_queue.extend(b"\x00\x00\x00\x00")
        return 0x00
