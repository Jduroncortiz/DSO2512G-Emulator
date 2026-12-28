"""Functional Allwinner F1C100s MUSB OTG controller model (EMU-04).

Extends EMU-02's disconnected model with real FIFO queues, EP0 control handshake,
bus-reset/connect signaling, and bulk IN/OUT transfer state so an internal
`VirtualUsbHost` can enumerate and exchange real CDC-ACM lines (`#VER`, `#STATUS`,
`#MEAS`, `#WAV3,1`, etc.) strictly through the unmodified firmware's MUSB driver.

Register map verified against `DSO2512G-Firmware/v10_firmware/shared_f1c100s/include/usb_hw.h`
and `usb_musb.c` (S: stock 0x80003F90..0x80004764, ISR 0x800204A8).
"""

from __future__ import annotations

from collections import deque

from dso_emu.bus.memory_bus import PeripheralDevice, ReadResult, WriteResult

# CSR0 bits
CSR0_RXPKTRDY = 0x0001
CSR0_TXPKTRDY = 0x0002
CSR0_SENTSTALL = 0x0004
CSR0_DATAEND = 0x0008
CSR0_SETUPEND = 0x0010
CSR0_SENDSTALL = 0x0020
CSR0_SVC_RXPKTRDY = 0x0040
CSR0_SVC_SETUPEND = 0x0080

# Bulk TXCSR / RXCSR bits
TXCSR_TXPKTRDY = 0x0001
RXCSR_RXPKTRDY = 0x0001


class SramCtrlPeripheral(PeripheralDevice):
    """Allwinner F1C100s SRAM control block at 0x01C00000 (size 0x100)."""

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
    """F1C100s MUSB OTG controller with real EP0/EP1 FIFO queues for virtual USB host."""

    def __init__(self, on_irq_change=None) -> None:
        super().__init__("USB_MUSB", 0x01C13000, 0x1000)
        self.on_irq_change = on_irq_change
        self.reset()

    def _update_irq(self) -> None:
        if self.on_irq_change is None:
            return
        pending = bool(
            (self.intrtx & self.intrtxe)
            or (self.intrrx & self.intrrxe)
            or (self.intrusb & self.intrusbe)
        )
        self.on_irq_change(pending)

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
        self.host_connected: bool = False
        self.high_speed: bool = True

        self._ep_txmaxp: list[int] = [0] * 8
        self._ep_csr0: list[int] = [0] * 8
        self._ep_rxmaxp: list[int] = [0] * 8
        self._ep_rxcsr: list[int] = [0] * 8
        self._ep_txfifosz: list[int] = [0] * 8
        self._ep_txfifoadd: list[int] = [0] * 8
        self._ep_rxfifosz: list[int] = [0] * 8
        self._ep_rxfifoadd: list[int] = [0] * 8

        # Per-endpoint FIFOs (device perspective: rx = host->device, tx = device->host)
        self._rx_fifo: list[bytearray] = [bytearray() for _ in range(8)]
        self._tx_fifo: list[bytearray] = [bytearray() for _ in range(8)]
        # Completed packets waiting for host to read (device->host)
        self.host_rx_queue: list[deque[bytes]] = [deque() for _ in range(8)]
        # Pending host->device packets when FIFO is busy
        self._host_tx_queue: list[deque[bytes]] = [deque() for _ in range(8)]

    @property
    def _ep(self) -> int:
        return self.index & 0x7

    @property
    def softconn(self) -> bool:
        return bool(self.power & 0x40)

    # ---- Virtual USB Host injection helpers (strictly register-level) ----
    def host_bus_reset(self, *, high_speed: bool = True) -> None:
        self.host_connected = True
        self.high_speed = high_speed
        self.faddr = 0
        self._rx_fifo = [bytearray() for _ in range(8)]
        self._tx_fifo = [bytearray() for _ in range(8)]
        for ep in range(8):
            self._ep_csr0[ep] = 0
            self._ep_rxcsr[ep] = 0
            self.host_rx_queue[ep].clear()
            self._host_tx_queue[ep].clear()
        self.intrusb |= 0x04  # RESET
        self._update_irq()

    def host_send_packet(self, ep: int, data: bytes) -> None:
        """Queue a packet from virtual host to device endpoint OUT/EP0."""
        ep &= 7
        self._host_tx_queue[ep].append(bytes(data))
        self._pump_host_to_device(ep)

    def _pump_host_to_device(self, ep: int) -> None:
        if ep == 0:
            if not (self._ep_csr0[0] & CSR0_RXPKTRDY) and self._host_tx_queue[0]:
                pkt = self._host_tx_queue[0].popleft()
                self._rx_fifo[0] = bytearray(pkt)
                self._ep_csr0[0] |= CSR0_RXPKTRDY
                self.intrtx |= 0x01
                self._update_irq()
        else:
            if not (self._ep_rxcsr[ep] & RXCSR_RXPKTRDY) and self._host_tx_queue[ep]:
                pkt = self._host_tx_queue[ep].popleft()
                self._rx_fifo[ep] = bytearray(pkt)
                self._ep_rxcsr[ep] |= RXCSR_RXPKTRDY
                self.intrrx |= (1 << ep)
                self._update_irq()

    def host_pop_packet(self, ep: int) -> bytes | None:
        ep &= 7
        if self.host_rx_queue[ep]:
            return self.host_rx_queue[ep].popleft()
        return None

    # ---- MMIO accessors ----
    def read(self, offset: int, size: int, pc: int) -> ReadResult:
        if 0x00 <= offset < 0x20:
            ep = offset // 4
            buf = self._rx_fifo[ep]
            chunk = bytes(buf[:size])
            del buf[:size]
            if len(chunk) < size:
                chunk += b"\x00" * (size - len(chunk))
            val = int.from_bytes(chunk, "little")
            return ReadResult(val, f"FIFO{ep}", "S" if self.host_connected else "SIMPLIFIED")

        if offset == 0x40:
            pwr = (self.power | 0x10) if (self.host_connected and self.high_speed) else (self.power & ~0x10)
            return ReadResult(pwr, "POWER", "S" if self.host_connected else "SIMPLIFIED")
        if offset == 0x42:
            return ReadResult(self.index, "INDEX", "S")
        if offset == 0x43:
            return ReadResult(self.vend0, "VEND0", "S")
        if offset == 0x44:
            return ReadResult(self.intrtx, "INTRTX", "S")
        if offset == 0x46:
            return ReadResult(self.intrrx, "INTRRX", "S")
        if offset == 0x48:
            return ReadResult(self.intrtxe, "INTRTXE", "S")
        if offset == 0x4A:
            return ReadResult(self.intrrxe, "INTRRXE", "S")
        if offset == 0x4C:
            return ReadResult(self.intrusb, "INTRUSB", "S")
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
            return ReadResult(len(self._rx_fifo[self._ep]), f"EP{self._ep}_COUNT0", "S")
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
            return ReadResult(self.phyctl, "PHYCTL", "SIMPLIFIED", "PHY tuning register")

        return ReadResult(
            0, f"OFF_0x{offset:03X}", "UNIMPLEMENTED", f"Undocumented MUSB offset 0x{offset:03X} ({size}B)", unsupported=True
        )

    def write(self, offset: int, size: int, value: int, pc: int) -> WriteResult:
        if 0x00 <= offset < 0x20:
            ep = offset // 4
            self._tx_fifo[ep].extend((value & ((1 << (8 * size)) - 1)).to_bytes(size, "little"))
            return WriteResult(f"FIFO{ep}", "S")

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
            self.intrtx &= ~(value & 0xFFFF)
            self._update_irq()
            return WriteResult("INTRTX", "S", "W1C")
        if offset == 0x46:
            self.intrrx &= ~(value & 0xFFFF)
            self._update_irq()
            return WriteResult("INTRRX", "S", "W1C")
        if offset == 0x48:
            self.intrtxe = value & 0xFFFF
            self._update_irq()
            return WriteResult("INTRTXE", "S")
        if offset == 0x4A:
            self.intrrxe = value & 0xFFFF
            self._update_irq()
            return WriteResult("INTRRXE", "S")
        if offset == 0x4C:
            self.intrusb &= ~(value & 0xFF)
            self._update_irq()
            return WriteResult("INTRUSB", "S", "W1C")
        if offset == 0x50:
            self.intrusbe = value & 0xFF
            self._update_irq()
            return WriteResult("INTRUSBE", "S")
        if offset == 0x80:
            self._ep_txmaxp[self._ep] = value & 0xFFFF
            return WriteResult(f"EP{self._ep}_TXMAXP", "S")
        if offset == 0x82:
            ep = self._ep
            v = value & 0xFFFF
            if ep == 0:
                if v & CSR0_SVC_RXPKTRDY:
                    self._ep_csr0[0] &= ~CSR0_RXPKTRDY
                    self._pump_host_to_device(0)
                if v & CSR0_SVC_SETUPEND:
                    self._ep_csr0[0] &= ~CSR0_SETUPEND
                if v & CSR0_TXPKTRDY:
                    # Flush device->host EP0 packet immediately into host RX queue
                    self.host_rx_queue[0].append(bytes(self._tx_fifo[0]))
                    self._tx_fifo[0].clear()
                    self._ep_csr0[0] &= ~CSR0_TXPKTRDY
                    self.intrtx |= 0x01
                if v & CSR0_DATAEND:
                    self._ep_csr0[0] &= ~CSR0_DATAEND
                if v & CSR0_SENDSTALL:
                    self._ep_csr0[0] |= CSR0_SENTSTALL
                    self.host_rx_queue[0].append(b"")  # mark stall completion
            else:
                self._ep_csr0[ep] = v
                if v & TXCSR_TXPKTRDY:
                    self.host_rx_queue[ep].append(bytes(self._tx_fifo[ep]))
                    self._tx_fifo[ep].clear()
                    self._ep_csr0[ep] &= ~TXCSR_TXPKTRDY
                    self.intrtx |= (1 << ep)
            return WriteResult(f"EP{ep}_CSR0", "S")
        if offset == 0x84:
            self._ep_rxmaxp[self._ep] = value & 0xFFFF
            return WriteResult(f"EP{self._ep}_RXMAXP", "S")
        if offset == 0x86:
            ep = self._ep
            was_ready = bool(self._ep_rxcsr[ep] & RXCSR_RXPKTRDY)
            self._ep_rxcsr[ep] = value & 0xFFFF
            if was_ready and not (self._ep_rxcsr[ep] & RXCSR_RXPKTRDY):
                self._pump_host_to_device(ep)
            return WriteResult(f"EP{ep}_RXCSR", "S")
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
            if size == 1:
                self.phyctl = (self.phyctl & ~0xFF) | (value & 0xFF)
            else:
                self.phyctl = value & 0xFFFFFFFF
            return WriteResult("PHYCTL", "SIMPLIFIED", "PHY tuning byte write stored")

        return WriteResult(
            f"OFF_0x{offset:03X}", "UNIMPLEMENTED", f"Undocumented MUSB offset 0x{offset:03X} ({size}B)", unsupported=True
        )
