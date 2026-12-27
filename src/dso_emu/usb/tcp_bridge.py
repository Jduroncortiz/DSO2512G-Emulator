"""Loopback TCP bridge exposing the real VirtualUsbHost over 127.0.0.1.

- Strictly loopback-bound (`127.0.0.1`).
- No kernel drivers, no physical USB access.
- ZERO duplicate command parser: every ASCII line is forwarded verbatim into
  `VirtualUsbHost` -> `UsbMusbPeripheral` (`0x01C13000`) -> actual ARM firmware.
- Serializes client requests with a lock so MUSB FIFOs are never corrupted.

Note: This is a software transport bridge for local PC clients — it is NOT
operating-system USB device enumeration.
"""

from __future__ import annotations

import socket
import threading
from typing import Callable

from dso_emu.usb.virtual_host import VirtualUsbHost


class TcpUsbBridge:
    """Line-oriented TCP server forwarding CDC commands to VirtualUsbHost."""

    def __init__(
        self,
        usb_host: VirtualUsbHost,
        step_fn: Callable[[int], object],
        *,
        host: str = "127.0.0.1",
        port: int = 15120,
    ) -> None:
        if host != "127.0.0.1":
            raise ValueError("TcpUsbBridge only permits loopback binding (127.0.0.1).")
        self.usb_host = usb_host
        self.step_fn = step_fn
        self.host = host
        self.port = port
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop_evt = threading.Event()
        self._req_lock = threading.Lock()
        self.requests_served: int = 0

    @property
    def running(self) -> bool:
        return self._sock is not None and not self._stop_evt.is_set()

    def start(self) -> int:
        if self.running:
            return self.port
        self._stop_evt.clear()
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((self.host, self.port))
        srv.listen(4)
        srv.settimeout(0.5)
        self.port = srv.getsockname()[1]
        self._sock = srv
        self._thread = threading.Thread(target=self._serve_loop, daemon=True)
        self._thread.start()
        return self.port

    def stop(self) -> None:
        self._stop_evt.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _serve_loop(self) -> None:
        assert self._sock is not None
        while not self._stop_evt.is_set():
            try:
                conn, _addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            t = threading.Thread(target=self._handle_client, args=(conn,), daemon=True)
            t.start()

    def _handle_client(self, conn: socket.socket) -> None:
        conn.settimeout(60.0)
        buf = b""
        try:
            while not self._stop_evt.is_set():
                data = conn.recv(4096)
                if not data:
                    break
                buf += data
                while b"\n" in buf:
                    raw_line, buf = buf.split(b"\n", 1)
                    cmd = raw_line.decode("ascii", errors="replace").strip()
                    if not cmd:
                        continue
                    with self._req_lock:
                        reply = self.usb_host.query(cmd, self.step_fn, max_rounds=12, chunk_insns=250_000)
                        self.requests_served += 1
                    conn.sendall((reply + "\n").encode("ascii", errors="replace"))
        except OSError:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass
