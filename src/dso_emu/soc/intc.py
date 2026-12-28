"""Allwinner F1C100s Interrupt Controller (INTC) model at 0x01C20400 (EMU-07).

Models the documented INTC register map so firmware can configure IRQ enable,
mask, pending (W1C), and vector base registers honestly.

Actual ARM IRQ delivery only occurs when the CPU's own `CPSR.I` bit (bit 7) is
clear — the emulator never forces interrupts enabled or calls firmware handlers
directly.
"""

from __future__ import annotations

from dso_emu.bus.memory_bus import PeripheralDevice, ReadResult, WriteResult

IRQ_USB_OTG = 26  # F1C100s USB OTG (MUSB) IRQ line


class IntcPeripheral(PeripheralDevice):
    """Allwinner F1C100s INTC at 0x01C20400 (size 0x400)."""

    def __init__(self) -> None:
        super().__init__("INTC", 0x01C20400, 0x400)
        self.reset()

    def reset(self) -> None:
        self.base_addr: int = 0
        self.pend: list[int] = [0, 0]
        self.enable: list[int] = [0, 0]
        self.mask: list[int] = [0, 0]
        self.resp: list[int] = [0, 0]
        self.ff: list[int] = [0, 0]
        self.prio: list[int] = [0, 0, 0, 0]
        self.nmi_ctrl: int = 0
        self.irq_delivery_count: int = 0

    def raise_irq(self, irq_num: int) -> None:
        if 0 <= irq_num < 64:
            self.pend[irq_num // 32] |= 1 << (irq_num % 32)

    def clear_irq(self, irq_num: int) -> None:
        if 0 <= irq_num < 64:
            self.pend[irq_num // 32] &= ~(1 << (irq_num % 32))

    def highest_pending_irq(self) -> int | None:
        for bank in (0, 1):
            active = self.pend[bank] & self.enable[bank] & ~self.mask[bank] & ~self.ff[bank]
            if active:
                bit = (active & -active).bit_length() - 1
                return bank * 32 + bit
        return None

    def has_pending_irq(self) -> bool:
        return self.highest_pending_irq() is not None

    def vector_offset(self) -> int:
        irq = self.highest_pending_irq()
        return (irq * 4) if irq is not None else 0

    def read(self, offset: int, size: int, pc: int) -> ReadResult:
        if offset == 0x000:
            return ReadResult(self.vector_offset(), "INTC_VECTOR", "I", "Highest enabled unmasked pending IRQ * 4")
        if offset == 0x004:
            return ReadResult(self.base_addr, "INTC_BASE_ADDR", "I")
        if offset == 0x00C:
            return ReadResult(self.nmi_ctrl, "INTC_NMI_CTRL", "I")
        if offset in (0x010, 0x014):
            b = (offset - 0x010) // 4
            return ReadResult(self.pend[b], f"INTC_PEND{b}", "I")
        if offset in (0x020, 0x024):
            b = (offset - 0x020) // 4
            return ReadResult(self.enable[b], f"INTC_EN{b}", "I")
        if offset in (0x030, 0x034):
            b = (offset - 0x030) // 4
            return ReadResult(self.mask[b], f"INTC_MASK{b}", "I")
        if offset in (0x040, 0x044):
            b = (offset - 0x040) // 4
            return ReadResult(self.resp[b], f"INTC_RESP{b}", "I")
        if offset in (0x050, 0x054):
            b = (offset - 0x050) // 4
            return ReadResult(self.ff[b], f"INTC_FF{b}", "I")
        if offset in (0x060, 0x064, 0x068, 0x06C):
            i = (offset - 0x060) // 4
            return ReadResult(self.prio[i], f"INTC_PRIO{i}", "I")
        return ReadResult(0, f"OFF_0x{offset:03X}", "UNIMPLEMENTED", "Undocumented INTC offset", unsupported=True)

    def write(self, offset: int, size: int, value: int, pc: int) -> WriteResult:
        v = value & 0xFFFFFFFF
        if offset == 0x004:
            self.base_addr = v
            return WriteResult("INTC_BASE_ADDR", "I")
        if offset == 0x00C:
            self.nmi_ctrl = v
            return WriteResult("INTC_NMI_CTRL", "I")
        if offset in (0x010, 0x014):
            b = (offset - 0x010) // 4
            self.pend[b] &= ~v  # write-1-to-clear
            return WriteResult(f"INTC_PEND{b}", "I", "W1C")
        if offset in (0x020, 0x024):
            b = (offset - 0x020) // 4
            self.enable[b] = v
            return WriteResult(f"INTC_EN{b}", "I")
        if offset in (0x030, 0x034):
            b = (offset - 0x030) // 4
            self.mask[b] = v
            return WriteResult(f"INTC_MASK{b}", "I")
        if offset in (0x040, 0x044):
            b = (offset - 0x040) // 4
            self.resp[b] = v
            return WriteResult(f"INTC_RESP{b}", "I")
        if offset in (0x050, 0x054):
            b = (offset - 0x050) // 4
            self.ff[b] = v
            return WriteResult(f"INTC_FF{b}", "I")
        if offset in (0x060, 0x064, 0x068, 0x06C):
            i = (offset - 0x060) // 4
            self.prio[i] = v
            return WriteResult(f"INTC_PRIO{i}", "I")
        return WriteResult(f"OFF_0x{offset:03X}", "UNIMPLEMENTED", "Undocumented INTC offset", unsupported=True)
