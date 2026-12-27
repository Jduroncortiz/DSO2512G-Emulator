"""Explicit, provenance-tagged Allwinner F1C100s peripheral models.

Every simplified behaviour is explicitly marked `SIMPLIFIED` with a justification note
in the returned ReadResult/WriteResult so traces never disguise emulation assumptions.
"""

from __future__ import annotations

from typing import Callable

from dso_emu.bus.memory_bus import PeripheralDevice, ReadResult, WriteResult
from dso_emu.fpga.v10_fpga import V10FpgaModel


class CcuPeripheral(PeripheralDevice):
    """Clock Control Unit (CCU) at 0x01C20000 (size 0x400).

    Evidence: `platform.h` / `platform.c` (S: 0x80003254), `f1c100s_uart.c`, `f1c100s_spi.c`.
    SIMPLIFIED: When PLL_CPU bit 31 (enable) is written, bit 28 (lock) is reported set so
    the stock/native PLL lock wait loop completes deterministically.
    """

    REGS = {
        0x000: ("PLL_CPU_CTRL", "S"),
        0x050: ("CPU_CLK_SRC", "S"),
        0x054: ("AHB_APB_HCLKC_CFG", "S"),
        0x060: ("BUS_CLK_GATING0", "S"),
        0x068: ("BUS_CLK_GATING2", "S"),
        0x0CC: ("USBPHY_CFG", "S"),
        0x200: ("PLL_STABLE_TIME0", "S"),
        0x204: ("PLL_STABLE_TIME1", "S"),
        0x2C0: ("BUS_SOFT_RST0", "S"),
        0x2D0: ("BUS_SOFT_RST2", "S"),
    }

    def __init__(self) -> None:
        super().__init__("CCU", 0x01C20000, 0x400)
        self._regs: dict[int, int] = {}

    def reset(self) -> None:
        self._regs.clear()

    def read(self, offset: int, size: int, pc: int) -> ReadResult:
        name, tag = self.REGS.get(offset, (f"OFF_0x{offset:03X}", "I"))
        val = self._regs.get(offset, 0)
        note = ""
        if offset == 0x000 and (val & 0x80000000):
            # SIMPLIFIED: model instant PLL lock after enable bit is written
            val |= 0x10000000
            tag = "SIMPLIFIED"
            note = "PLL_CPU lock bit 28 asserted (instant lock model)"
        return ReadResult(val, name, tag, note)

    def write(self, offset: int, size: int, value: int, pc: int) -> WriteResult:
        name, tag = self.REGS.get(offset, (f"OFF_0x{offset:03X}", "I"))
        self._regs[offset] = value & 0xFFFFFFFF
        return WriteResult(name, tag)


class PioPeripheral(PeripheralDevice):
    """PIO / GPIO Controller at 0x01C20800 (size 0x400).

    Evidence: `f1c100s_pio.h` (port stride 0x24; PD=0x01C2086C, PE=0x01C20890, PF=0x01C208B4).
    """

    PORT_NAMES = ("PA", "PB", "PC", "PD", "PE", "PF")

    def __init__(
        self,
        *,
        on_pd_write: Callable[[int], None] | None = None,
        pd_in_provider: Callable[[], int] | None = None,
        pe_in_provider: Callable[[], int] | None = None,
    ) -> None:
        super().__init__("PIO", 0x01C20800, 0x400)
        self._regs: dict[int, int] = {}
        self.on_pd_write = on_pd_write
        self.pd_in_provider = pd_in_provider
        self.pe_in_provider = pe_in_provider

    def reset(self) -> None:
        self._regs.clear()

    def _decode(self, offset: int) -> tuple[str, str]:
        port_idx = offset // 0x24
        port_off = offset % 0x24
        if port_idx < len(self.PORT_NAMES):
            p = self.PORT_NAMES[port_idx]
            if port_off < 0x10:
                return f"{p}_CFG{port_off // 4}", "S"
            if port_off == 0x10:
                return f"{p}_DAT", "S"
            if port_off in (0x14, 0x18):
                return f"{p}_DRV{(port_off - 0x14) // 4}", "I"
            if port_off in (0x1C, 0x20):
                return f"{p}_PUL{(port_off - 0x1C) // 4}", "S"
        return f"OFF_0x{offset:03X}", "I"

    def read(self, offset: int, size: int, pc: int) -> ReadResult:
        name, tag = self._decode(offset)
        val = self._regs.get(offset, 0)
        if offset == 0x7C and self.pd_in_provider is not None:  # PD_DAT = 3*0x24 + 0x10 = 0x7C
            val = (val & ~0x1800) | (self.pd_in_provider() & 0x1800)
        elif offset == 0xA0 and self.pe_in_provider is not None:  # PE_DAT = 4*0x24 + 0x10 = 0xA0
            val = (val & ~0x0800) | (self.pe_in_provider() & 0x0800)
        return ReadResult(val, name, tag)

    def write(self, offset: int, size: int, value: int, pc: int) -> WriteResult:
        name, tag = self._decode(offset)
        v = value & 0xFFFFFFFF
        self._regs[offset] = v
        if offset == 0x7C and self.on_pd_write is not None:
            self.on_pd_write(v)
        return WriteResult(name, tag)


class TimerWatchdogPeripheral(PeripheralDevice):
    """Timer 0/1 and Watchdog block at 0x01C20C00 (size 0x400).

    Evidence: `f1c100s_timer.h` / `f1c100s_timer.c` (TMR1 @ +0x20, S) and
    `platform.h` / `platform.c` (WDOG @ +0xB0, S).
    SIMPLIFIED:
    - Writing TMR1_CTRL reload bit 1 self-clears on read (hardware reload handshake).
    - Reading TMR1_CUR (+0x28) decrements a deterministic software counter (300 ticks/read)
      so bounded delay loops terminate deterministically without stalling emulation.
    - Watchdog writes are recorded without triggering resets in EMU-01.
    """

    def __init__(self) -> None:
        super().__init__("TMR_WDOG", 0x01C20C00, 0x400)
        self._regs: dict[int, int] = {}
        self._tmr1_cur: int = 0xFFFFFFFF

    def reset(self) -> None:
        self._regs.clear()
        self._tmr1_cur = 0xFFFFFFFF

    def _name(self, offset: int) -> tuple[str, str]:
        mapping = {
            0x20: ("TMR1_CTRL", "S"),
            0x24: ("TMR1_INTV", "S"),
            0x28: ("TMR1_CUR", "S"),
            0xB0: ("WDOG_CTRL", "S"),
            0xB4: ("WDOG_CFG", "S"),
            0xB8: ("WDOG_MODE", "S"),
        }
        return mapping.get(offset, (f"OFF_0x{offset:03X}", "I"))

    def read(self, offset: int, size: int, pc: int) -> ReadResult:
        name, tag = self._name(offset)
        if offset == 0x20:
            val = self._regs.get(offset, 0) & ~0x2  # self-cleared reload bit
            self._regs[offset] = val
            return ReadResult(val, name, "SIMPLIFIED", "TMR1 reload bit 1 self-cleared")
        if offset == 0x28:
            val = self._tmr1_cur
            # Deterministic step per read so delay_us/delay_ms complete reliably
            self._tmr1_cur = (self._tmr1_cur - 300) & 0xFFFFFFFF
            return ReadResult(val, name, "SIMPLIFIED", "Deterministic -300 tick/read countdown")
        return ReadResult(self._regs.get(offset, 0), name, tag)

    def write(self, offset: int, size: int, value: int, pc: int) -> WriteResult:
        name, tag = self._name(offset)
        v = value & 0xFFFFFFFF
        self._regs[offset] = v
        note = ""
        if offset == 0x24:
            self._tmr1_cur = v
        elif offset == 0x20 and (v & 0x2):
            self._tmr1_cur = self._regs.get(0x24, 0xFFFFFFFF)
            note = "TMR1 reload requested"
        elif offset == 0xB0 and v == 0x14AF:
            note = "Watchdog feed key 0x14AF"
        return WriteResult(name, tag, note)


class PwmPeripheral(PeripheralDevice):
    """PWM controller at 0x01C21000 (size 0x400).

    Evidence: `f1c100s_pwm.h` / `f1c100s_pwm.c` (S: 0x80001BEC/0x80001D14/0x80001C7C).
    SIMPLIFIED: Ready bits (e.g., bit 29 for CH1) are always clear (0 = not busy).
    """

    def __init__(self) -> None:
        super().__init__("PWM", 0x01C21000, 0x400)
        self._regs: dict[int, int] = {}

    def reset(self) -> None:
        self._regs.clear()

    def read(self, offset: int, size: int, pc: int) -> ReadResult:
        names = {0x00: "PWM_CTRL", 0x04: "PWM_CH0_PRD", 0x08: "PWM_CH1_PRD"}
        name = names.get(offset, f"OFF_0x{offset:03X}")
        val = self._regs.get(offset, 0)
        if offset == 0x00:
            val &= ~(1 << 29)  # CH1 ready
            return ReadResult(val, name, "SIMPLIFIED", "PWM CH1 busy bit 29 clear (ready)")
        return ReadResult(val, name, "S" if offset in names else "I")

    def write(self, offset: int, size: int, value: int, pc: int) -> WriteResult:
        names = {0x00: "PWM_CTRL", 0x04: "PWM_CH0_PRD", 0x08: "PWM_CH1_PRD"}
        name = names.get(offset, f"OFF_0x{offset:03X}")
        self._regs[offset] = value & 0xFFFFFFFF
        return WriteResult(name, "S" if offset in names else "I")


class LradcPeripheral(PeripheralDevice):
    """LRADC block at 0x01C23400 (size 0x400).

    Evidence: `platform.h` (S: 0x80014BC0, CTRL +0x00, DATA0 +0x0C).
    """

    def __init__(self) -> None:
        super().__init__("LRADC", 0x01C23400, 0x400)
        self._regs: dict[int, int] = {}

    def reset(self) -> None:
        self._regs.clear()

    def read(self, offset: int, size: int, pc: int) -> ReadResult:
        if offset == 0x00:
            return ReadResult(self._regs.get(0x00, 0), "LRADC_CTRL", "S")
        if offset == 0x0C:
            # SIMPLIFIED: nominal healthy battery ADC reading (~3.9 V / 0x32 of 0x3F)
            return ReadResult(0x32, "LRADC_DATA0", "SIMPLIFIED", "Nominal healthy battery voltage model (0x32)")
        return ReadResult(self._regs.get(offset, 0), f"OFF_0x{offset:03X}", "I")

    def write(self, offset: int, size: int, value: int, pc: int) -> WriteResult:
        name = "LRADC_CTRL" if offset == 0x00 else f"OFF_0x{offset:03X}"
        self._regs[offset] = value & 0xFFFFFFFF
        return WriteResult(name, "S" if offset == 0x00 else "I")


class Uart16550Peripheral(PeripheralDevice):
    """16550-compatible UART (UART0 @ 0x01C25000, UART1 @ 0x01C25400, UART2 @ 0x01C25800).

    Evidence: `f1c100s_uart.h` / `f1c100s_uart.c` (S: 0x80003448).
    Captures transmitted bytes via callback and reports LSR.THRE (0x20) + LSR.TEMT (0x40) ready.
    """

    def __init__(self, index: int, on_tx: Callable[[int], None] | None = None) -> None:
        base = 0x01C25000 + 0x400 * index
        super().__init__(f"UART{index}", base, 0x400)
        self.index = index
        self.on_tx = on_tx
        self._regs: dict[int, int] = {}
        self.tx_bytes = bytearray()

    def reset(self) -> None:
        self._regs.clear()
        self.tx_bytes.clear()

    @property
    def _dlab(self) -> bool:
        return bool(self._regs.get(0x0C, 0) & 0x80)

    def read(self, offset: int, size: int, pc: int) -> ReadResult:
        if offset == 0x00:
            return ReadResult(self._regs.get(0x00, 0), "DLL" if self._dlab else "RBR", "S")
        if offset == 0x04:
            return ReadResult(self._regs.get(0x04, 0), "DLH" if self._dlab else "IER", "S")
        if offset == 0x08:
            return ReadResult(0x01, "IIR", "SIMPLIFIED", "No pending IRQ")
        if offset == 0x0C:
            return ReadResult(self._regs.get(0x0C, 0), "LCR", "S")
        if offset == 0x10:
            return ReadResult(self._regs.get(0x10, 0), "MCR", "S")
        if offset == 0x14:
            # LSR: THRE (bit 5) and TEMT (bit 6) set -> transmitter empty/ready
            return ReadResult(0x60, "LSR", "SIMPLIFIED", "TX FIFO always ready (THRE|TEMT)")
        return ReadResult(self._regs.get(offset, 0), f"OFF_0x{offset:03X}", "I")

    def write(self, offset: int, size: int, value: int, pc: int) -> WriteResult:
        v = value & 0xFFFFFFFF
        if offset == 0x00 and not self._dlab:
            b = v & 0xFF
            self.tx_bytes.append(b)
            if self.on_tx is not None:
                self.on_tx(b)
            ch = chr(b) if 32 <= b < 127 else f"0x{b:02X}"
            return WriteResult("THR", "S", f"TX byte '{ch}'")
        names = {
            0x00: "DLL",
            0x04: "DLH" if self._dlab else "IER",
            0x08: "FCR",
            0x0C: "LCR",
            0x10: "MCR",
        }
        self._regs[offset] = v
        return WriteResult(names.get(offset, f"OFF_0x{offset:03X}"), "S" if offset in names else "I")


class SpiPeripheral(PeripheralDevice):
    """F1C100s SPI master (SPI0 @ 0x01C05000, SPI1 @ 0x01C06000).

    Evidence: `f1c100s_spi.h` / `f1c100s_spi.c` (S: 0x8001CA38 / 0x8001C9E8 / 0x8001CB84).
    Optionally wired to an attached slave model (e.g., `V10FpgaModel` on SPI1).
    """

    def __init__(self, index: int, slave: V10FpgaModel | None = None) -> None:
        base = 0x01C05000 if index == 0 else 0x01C06000
        super().__init__(f"SPI{index}", base, 0x1000)
        self.index = index
        self.slave = slave
        self._regs: dict[int, int] = {}
        self._tx_fifo = bytearray()
        self._rx_fifo = bytearray()

    def reset(self) -> None:
        self._regs.clear()
        self._tx_fifo.clear()
        self._rx_fifo.clear()
        if self.slave is not None:
            self.slave.reset()

    def _name(self, offset: int) -> tuple[str, str]:
        mapping = {
            0x04: ("GCR", "S"),
            0x08: ("TCR", "S"),
            0x18: ("FCR", "S"),
            0x1C: ("FSR", "S"),
            0x24: ("CCR", "S"),
            0x30: ("MBC", "S"),
            0x34: ("MTC", "S"),
            0x38: ("BCC", "S"),
            0x200: ("TXD", "S"),
            0x300: ("RXD", "S"),
        }
        return mapping.get(offset, (f"OFF_0x{offset:03X}", "I"))

    def read(self, offset: int, size: int, pc: int) -> ReadResult:
        name, tag = self._name(offset)
        if offset == 0x04:
            # Self-clear soft reset bit 31
            val = self._regs.get(0x04, 0) & ~0x80000000
            self._regs[0x04] = val
            return ReadResult(val, name, "SIMPLIFIED", "SPI GCR soft-reset bit 31 self-cleared")
        if offset == 0x1C:
            return ReadResult(len(self._rx_fifo) & 0xFF, name, "S", f"RX FIFO level = {len(self._rx_fifo)}")
        if offset == 0x300:
            val = self._rx_fifo.pop(0) if self._rx_fifo else 0
            return ReadResult(val, name, "S")
        return ReadResult(self._regs.get(offset, 0), name, tag)

    def write(self, offset: int, size: int, value: int, pc: int) -> WriteResult:
        name, tag = self._name(offset)
        v = value & 0xFFFFFFFF
        if offset == 0x18 and (v & 0x80008000):
            self._tx_fifo.clear()
            self._rx_fifo.clear()
            self._regs[offset] = v & ~0x80008000
            return WriteResult(name, "SIMPLIFIED", "TX/RX FIFO reset")
        if offset == 0x200:
            self._tx_fifo.append(v & 0xFF)
            return WriteResult(name, tag, f"TXD push 0x{v & 0xFF:02X}")
        self._regs[offset] = v
        if offset == 0x08:
            # Track software CS (SS_LEVEL bit 7, active low)
            if self.slave is not None:
                cs_asserted = (v & 0x80) == 0
                self.slave.set_cs(cs_asserted)
            if v & 0x80000000:
                self._run_exchange()
                self._regs[0x08] = v & ~0x80000000
                return WriteResult(name, "SIMPLIFIED", "XCH burst executed synchronously")
        return WriteResult(name, tag)

    def _run_exchange(self) -> None:
        mbc = self._regs.get(0x30, 0) & 0xFFFFFF
        for _ in range(mbc):
            txb = self._tx_fifo.pop(0) if self._tx_fifo else 0x00
            if self.slave is not None:
                rxb = self.slave.xfer_byte(txb)
            else:
                rxb = 0xFF  # Unpopulated bus / no flash image attached
            self._rx_fifo.append(rxb & 0xFF)


class UnsupportedPeripheralStub(PeripheralDevice):
    """Explicit placeholder for known F1C100s blocks not yet modeled in EMU-01.

    Every access is flagged as `UNSUPPORTED` rather than silently returning fabricated values.
    """

    def __init__(self, name: str, base: int, size: int, reason: str) -> None:
        super().__init__(name, base, size)
        self.reason = reason

    def reset(self) -> None:
        pass

    def read(self, offset: int, size: int, pc: int) -> ReadResult:
        return ReadResult(0, f"OFF_0x{offset:03X}", "UNIMPLEMENTED", self.reason, unsupported=True)

    def write(self, offset: int, size: int, value: int, pc: int) -> WriteResult:
        return WriteResult(f"OFF_0x{offset:03X}", "UNIMPLEMENTED", self.reason, unsupported=True)
