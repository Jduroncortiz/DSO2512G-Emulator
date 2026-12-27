"""Internal Virtual USB Host driving real MUSB EP0/EP1 transactions.

Performs genuine USB enumeration (bus reset -> SET_ADDRESS -> SET_CONFIGURATION ->
GET_DESCRIPTOR) and bulk CDC-ACM transfers (`#VER`, `#CAPS`, `#STATUS`, `#SET?`,
`#MEAS`, `#WAV2`, `#WAV3`) strictly through the emulated `UsbMusbPeripheral` registers.
Never calls firmware command-parser functions directly.
"""

from __future__ import annotations

import struct
from typing import Callable

from dso_emu.soc.usb_musb import UsbMusbPeripheral


class VirtualUsbHost:
    """Host-side CDC-ACM driver talking to the firmware's real MUSB device stack."""

    def __init__(self, musb: UsbMusbPeripheral) -> None:
        self.musb = musb
        self.enumerated: bool = False
        self.device_descriptor: bytes = b""
        self.rx_buffer = bytearray()

    def enumerate(self, step_fn: Callable[[int], object], *, chunk_insns: int = 200_000) -> bool:
        """Run USB bus reset, GET_DESCRIPTOR, SET_ADDRESS(1), and SET_CONFIGURATION(1)."""
        self.musb.host_bus_reset(high_speed=True)
        step_fn(chunk_insns)

        # GET_DESCRIPTOR (Device, 18 bytes)
        setup_dev = struct.pack("<BBHHH", 0x80, 0x06, 0x0100, 0, 18)
        self.musb.host_send_packet(0, setup_dev)
        step_fn(chunk_insns)
        desc = self.musb.host_pop_packet(0)
        if desc:
            self.device_descriptor = desc

        # SET_ADDRESS (1)
        setup_addr = struct.pack("<BBHHH", 0x00, 0x05, 1, 0, 0)
        self.musb.host_send_packet(0, setup_addr)
        step_fn(chunk_insns * 2)

        # SET_CONFIGURATION (1) -> firmware configures EP1 IN/OUT bulk
        setup_cfg = struct.pack("<BBHHH", 0x00, 0x09, 1, 0, 0)
        self.musb.host_send_packet(0, setup_cfg)
        step_fn(chunk_insns * 2)

        self.enumerated = bool(self.musb.faddr == 1)
        return self.enumerated

    def send_line(self, command: str) -> None:
        """Queue an ASCII CDC command line on bulk EP1 OUT."""
        line = command.rstrip("\r\n") + "\n"
        self.musb.host_send_packet(1, line.encode("ascii"))

    def drain_rx(self) -> str:
        """Collect all pending bulk EP1 IN packets received from the firmware."""
        while True:
            pkt = self.musb.host_pop_packet(1)
            if pkt is None:
                break
            self.rx_buffer.extend(pkt)
        out = self.rx_buffer.decode("ascii", errors="replace")
        self.rx_buffer.clear()
        return out

    def query(
        self,
        command: str,
        step_fn: Callable[[int], object],
        *,
        max_rounds: int = 8,
        chunk_insns: int = 500_000,
    ) -> str:
        """Send a CDC command and run firmware until a complete line reply arrives."""
        self.send_line(command)
        buf = ""
        for _ in range(max_rounds):
            step_fn(chunk_insns)
            buf += self.drain_rx()
            if "\n" in buf:
                break
        return buf.strip()
