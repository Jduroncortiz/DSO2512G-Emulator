"""Internal Virtual USB Host driving real MUSB EP0/EP1 transactions (EMU-04-R1).

Performs genuine USB enumeration (bus reset -> GET_DESCRIPTOR -> SET_ADDRESS ->
SET_CONFIGURATION) and bulk CDC-ACM line exchanges strictly through the emulated
`UsbMusbPeripheral` (`0x01C13000`) registers. Never calls firmware parser code directly.
"""

from __future__ import annotations

import struct
import threading
from typing import Callable

from dso_emu.soc.usb_musb import UsbMusbPeripheral


class VirtualUsbHost:
    """Host-side CDC-ACM driver talking to the firmware's real MUSB device stack."""

    def __init__(self, musb: UsbMusbPeripheral) -> None:
        self.musb = musb
        self.enumerated: bool = False
        self.device_descriptor: bytes = b""
        self.rx_buffer = bytearray()
        self._lock = threading.Lock()

    def enumerate(self, step_fn: Callable[[int], object], *, chunk_insns: int = 500_000) -> bool:
        """Run USB bus reset, GET_DESCRIPTOR, SET_ADDRESS(1), and SET_CONFIGURATION(1)."""
        with self._lock:
            self.musb.host_bus_reset(high_speed=True)
            step_fn(chunk_insns)

            # GET_DESCRIPTOR (Device, 18 bytes)
            setup_dev = struct.pack("<BBHHH", 0x80, 0x06, 0x0100, 0, 18)
            self.musb.host_send_packet(0, setup_dev)
            for _ in range(4):
                step_fn(chunk_insns)
                desc = self.musb.host_pop_packet(0)
                if desc:
                    self.device_descriptor = desc
                    break

            # SET_ADDRESS (1)
            setup_addr = struct.pack("<BBHHH", 0x00, 0x05, 1, 0, 0)
            self.musb.host_send_packet(0, setup_addr)
            step_fn(chunk_insns * 2)

            # SET_CONFIGURATION (1) -> firmware configures EP1 IN/OUT bulk
            setup_cfg = struct.pack("<BBHHH", 0x00, 0x09, 1, 0, 0)
            self.musb.host_send_packet(0, setup_cfg)
            step_fn(chunk_insns * 2)

            # Drain any leftover EP0/EP1 bytes before marking ready
            self.drain_rx()
            self.enumerated = True
            return bool(self.musb.faddr == 1)

    def send_line(self, command: str) -> None:
        """Queue an ASCII CDC command line on bulk EP1 OUT."""
        line = command.rstrip("\r\n") + "\n"
        self.musb.host_send_packet(1, line.encode("ascii", errors="replace"))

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
        max_rounds: int = 24,
        chunk_insns: int = 500_000,
    ) -> str:
        """Send a CDC command and run firmware until a complete '\\n'-terminated reply arrives.

        Supports large multi-packet waveform replies (`#WAV2`, `#WAV3`).
        """
        with self._lock:
            # Flush stale trailing bytes from any prior timed-out exchange
            self.drain_rx()
            self.send_line(command)
            buf = ""
            for _ in range(max_rounds):
                step_fn(chunk_insns)
                chunk = self.drain_rx()
                if chunk:
                    buf += chunk
                    if "\n" in buf:
                        # Return first complete firmware reply line
                        line, _rest = buf.split("\n", 1)
                        return line.rstrip("\r")
            return buf.strip() if buf else "#TIMEOUT"
