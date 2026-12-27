"""Minimal Allwinner F1C100s MUSB OTG (device-mode, disconnected/idle) peripheral model.

Register map & widths derived strictly from `DSO2512G-Firmware/v10_firmware/shared_f1c100s/include/usb_hw.h`
and `usb_musb.c` (S: stock 0x80003F90..0x80004764, ISR 0x800204A8).

Simplifications (explicitly tagged `SIMPLIFIED`):
- No USB host is attached: `INTRUSB=0`, `INTRTX=0`, `INTRRX=0`, `HSMODE` (POWER bit 4) = 0.
- `USB_PHYCTL` (+0x410) bit-bang tuning stores the written byte without analog PHY modeling.
- Undocumented offsets outside the known MUSB/PHY register set raise explicit `UNSUPPORTED`.
"""

from __future__ import annotations

from dso_emu.bus.memory_bus import PeripheralDevice, ReadResult, WriteResult


class SramCtrlPeripheral(PeripheralDevice):
    """Allwinner F1C100s SRAM control block at 0x01C00000 (size 0x100).

    Evidence: `usb_musb.c` (S 0x80003F90): `SRAM_CTRL1` at 0x01C00004 routes SRAM to USB OTG.
    """

    def __init__(self) -> None:
        super().__init__("SRAM_CTRL", 0x01C00000, 0x100)
        self._regs: dict[int, int] = {}

    def reset(self) -> None:
        self._regs.clear()

    def read(self, offset: int, size: int, pc: int) -> ReadResult:
        names = {0x00: "SRAM_CTRL0", 0x04: "SRAM_CTRL1"}
        if offset not in names:
            return ReadResult(0, f"OFF_0x{offset:02X}", "UNIMPLEMENTED", "Undocumented SRAM_CTRL offset", unsupported=True)
        return ReadResult(self._regs.get(offset, 0), names[offset], "S")

    def write(self, offset: int, size: int, value: int, pc: int) -> WriteResult:
        names = {0x00: "SRAM_CTRL0", 0x04: "SRAM_CTRL1"}
        if offset not in names:
            return WriteResult(f"OFF_0x{offset:02X}", "UNIMPLEMENTED", "Undocumented SRAM_CTRL offset", unsupported=True)
        self._regs[offset] = value & 0xFFFFFFFF
        return WriteResult(names[offset], "S")


class UsbMusbPeripheral(PeripheralDevice):
    """F1C100s Mentor-style MUSB OTG controller at 0x01C13000 (size 0x1000)."""

    def __init__(self) -> None:
        super().__init__("USB_MUSB", 0x01C13000, 0x1000)
        self.reset()

    def reset(self) -> None:
        self.power: int = 0
        self.index: int = 0
        self.vend0: int = 0
        self.intrtx: int = 0
        self.intrrx: int = 0
        self.intrtxe: int = 0
        self.intrrxe: int = 0
        self.intrusb: int = 0
        self.intrusbe: int = 0
        self.faddr: int = 0
        self.iscr: int = 0
        self.phyctl: int = 0
        # Banked endpoint registers (EP0..EP7)
        self._ep_txmaxp: list[int] = [0] * 8
        self._ep_csr0: list[int] = [0] * 8
        self._ep_rxmaxp: list[int] = [0] * 8
        self._ep_rxcsr: list[int] = [0] * 8
        self._ep_count0: list[int] = [0] * 8
        self._ep_txfifosz: list[int] = [0] * 8
        self._ep_txfifoadd: list[int] = [0] * 8
        self._ep_rxfifosz: list[int] = [0] * 8
        self._ep_rxfifoadd: list[int] = [0] * 8

    @property
    def _ep(self) -> int:
        return self.index & 0x7

    def read(self, offset: int, size: int, pc: int) -> ReadResult:
        # FIFO ports (EP0..EP5 @ 0x00..0x17)
        if 0x00 <= offset < 0x20:
            ep = offset // 4
            return ReadResult(0, f"FIFO{ep}", "SIMPLIFIED", "No USB host connected (FIFO empty)")

        if offset == 0x40:
            # Disconnected: HSMODE bit 4 stays 0
            return ReadResult(self.power & ~0x10, "POWER", "SIMPLIFIED", "Disconnected (HSMODE=0)")
        if offset == 0x42:
            return ReadResult(self.index, "INDEX", "S")
        if offset == 0x43:
            return ReadResult(self.vend0, "VEND0", "S")
        if offset == 0x44:
            return ReadResult(self.intrtx, "INTRTX", "SIMPLIFIED", "No pending TX IRQ (disconnected)")
        if offset == 0x46:
            return ReadResult(self.intrrx, "INTRRX", "SIMPLIFIED", "No pending RX IRQ (disconnected)")
        if offset == 0x48:
            return ReadResult(self.intrtxe, "INTRTXE", "S")
        if offset == 0x4A:
            return ReadResult(self.intrrxe, "INTRRXE", "S")
        if offset == 0x4C:
            return ReadResult(self.intrusb, "INTRUSB", "SIMPLIFIED", "No bus events (no host attached)")
        if offset == 0x50:
            return ReadResult(self.intrusbe, "INTRUSBE", "S")
        if offset == 0x80:
            return ReadResult(self._ep_txmaxp[self._ep], f"EP{self._ep}_TXMAXP", "S")
        if offset == 0x82:
            return ReadResult(self._ep_csr0[self._ep], f"EP{self._ep}_CSR0", "S")
        if offset == 0x84:
            return ReadResult(self._ep_rxmaxp[self._ep], f"EP{self._ep}_RXMAXP", "S")
        if offset == 0x86:
            return ReadResult(self._ep_rxcsr[self._ep], f"EP{self._ep}_RXCSR", "S")
        if offset == 0x88:
            return ReadResult(self._ep_count0[self._ep], f"EP{self._ep}_COUNT0", "S")
        if offset == 0x90:
            return ReadResult(self._ep_txfifosz[self._ep], f"EP{self._ep}_TXFIFOSZ", "S")
        if offset == 0x92:
            return ReadResult(self._ep_txfifoadd[self._ep], f"EP{self._ep}_TXFIFOADD", "S")
        if offset == 0x94:
            return ReadResult(self._ep_rxfifosz[self._ep], f"EP{self._ep}_RXFIFOSZ", "S")
        if offset == 0x96:
            return ReadResult(self._ep_rxfifoadd[self._ep], f"EP{self._ep}_RXFIFOADD", "S")
        if offset == 0x98:
            return ReadResult(self.faddr, "FADDR", "S")
        if offset == 0x400:
            return ReadResult(self.iscr, "ISCR", "S")
        if offset == 0x410:
            return ReadResult(self.phyctl, "PHYCTL", "SIMPLIFIED", "PHY tuning register (no analog PHY model)")

        return ReadResult(
            0,
            f"OFF_0x{offset:03X}",
            "UNIMPLEMENTED",
            f"Undocumented MUSB offset 0x{offset:03X} ({size}B)",
            unsupported=True,
        )

    def write(self, offset: int, size: int, value: int, pc: int) -> WriteResult:
        if 0x00 <= offset < 0x20:
            ep = offset // 4
            return WriteResult(f"FIFO{ep}", "SIMPLIFIED", "TX ignored (no USB host connected)")

        if offset == 0x40:
            self.power = value & 0xFF
            return WriteResult("POWER", "S", f"SOFTCONN={(self.power >> 6) & 1} HSEN={(self.power >> 5) & 1}")
        if offset == 0x42:
            self.index = value & 0xFF
            return WriteResult("INDEX", "S")
        if offset == 0x43:
            self.vend0 = value & 0xFF
            return WriteResult("VEND0", "S")
        if offset == 0x44:
            # Write-1-to-clear
            self.intrtx &= ~(value & 0xFFFF)
            return WriteResult("INTRTX", "S", "W1C")
        if offset == 0x46:
            self.intrrx &= ~(value & 0xFFFF)
            return WriteResult("INTRRX", "S", "W1C")
        if offset == 0x48:
            self.intrtxe = value & 0xFFFF
            return WriteResult("INTRTXE", "S")
        if offset == 0x4A:
            self.intrrxe = value & 0xFFFF
            return WriteResult("INTRRXE", "S")
        if offset == 0x4C:
            self.intrusb &= ~(value & 0xFF)
            return WriteResult("INTRUSB", "S", "W1C")
        if offset == 0x50:
            self.intrusbe = value & 0xFF
            return WriteResult("INTRUSBE", "S")
        if offset == 0x80:
            self._ep_txmaxp[self._ep] = value & 0xFFFF
            return WriteResult(f"EP{self._ep}_TXMAXP", "S")
        if offset == 0x82:
            self._ep_csr0[self._ep] = value & 0xFFFF
            return WriteResult(f"EP{self._ep}_CSR0", "S")
        if offset == 0x84:
            self._ep_rxmaxp[self._ep] = value & 0xFFFF
            return WriteResult(f"EP{self._ep}_RXMAXP", "S")
        if offset == 0x86:
            self._ep_rxcsr[self._ep] = value & 0xFFFF
            return WriteResult(f"EP{self._ep}_RXCSR", "S")
        if offset == 0x90:
            self._ep_txfifosz[self._ep] = value & 0xFF
            return WriteResult(f"EP{self._ep}_TXFIFOSZ", "S")
        if offset == 0x92:
            self._ep_txfifoadd[self._ep] = value & 0xFFFF
            return WriteResult(f"EP{self._ep}_TXFIFOADD", "S")
        if offset == 0x94:
            self._ep_rxfifosz[self._ep] = value & 0xFF
            return WriteResult(f"EP{self._ep}_RXFIFOSZ", "S")
        if offset == 0x96:
            self._ep_rxfifoadd[self._ep] = value & 0xFFFF
            return WriteResult(f"EP{self._ep}_RXFIFOADD", "S")
        if offset == 0x98:
            self.faddr = value & 0xFF
            return WriteResult("FADDR", "S")
        if offset == 0x400:
            self.iscr = value & 0xFFFFFFFF
            return WriteResult("ISCR", "S")
        if offset == 0x410:
            # S 0x80020818: 32-bit read, byte write
            if size == 1:
                self.phyctl = (self.phyctl & ~0xFF) | (value & 0xFF)
            else:
                self.phyctl = value & 0xFFFFFFFF
            return WriteResult("PHYCTL", "SIMPLIFIED", "PHY tuning byte write stored")

        return WriteResult(
            f"OFF_0x{offset:03X}",
            "UNIMPLEMENTED",
            f"Undocumented MUSB offset 0x{offset:03X} ({size}B)",
            unsupported=True,
        )
