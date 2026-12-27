"""Virtual read-only SPI0 NOR flash model (Winbond W25Q32JV, 4 MiB).

Supports:
- Blank/erased default flash (all 0xFF — explicitly identified).
- Optional locally supplied flash dump file (NEVER distributed or committed).
- Standard read-only SPI commands:
  - `0x03` READ DATA (24-bit big-endian address + sequential bytes)
  - `0x9F` JEDEC ID (`EF 40 16` per operator-reported W25Q32JV in `HARDWARE_ARCHITECTURE.md`)
  - `0x90` Manufacturer/Device ID (`EF 15`)
  - `0xAB` Release Power-down / Device ID (`15`)
"""

from __future__ import annotations

from pathlib import Path

W25Q32_SIZE = 4 * 1024 * 1024  # 4 MiB


class SpiNorFlashModel:
    """Read-only SPI0 NOR flash slave compatible with `SpiPeripheral`."""

    def __init__(self, image_path: str | Path | None = None, *, size: int = W25Q32_SIZE) -> None:
        self.size = size
        self.source = "blank-0xFF"
        self.data = bytearray(b"\xFF" * size)
        self._cmd_buf = bytearray()
        self._addr: int = 0
        self._mode: str = "idle"
        self._id_bytes: bytes = b""
        self._id_idx: int = 0
        self.read_bytes_count: int = 0
        self.commands_seen: list[str] = []

        if image_path is not None:
            self.load_file(image_path)

    def load_file(self, path: str | Path) -> None:
        p = Path(path).resolve()
        raw = p.read_bytes()
        if len(raw) > self.size:
            raise ValueError(f"NOR image too large: {len(raw)} B > {self.size} B")
        self.data = bytearray(b"\xFF" * self.size)
        self.data[: len(raw)] = raw
        self.source = f"file:{p.name} ({len(raw)} B)"

    def reset(self) -> None:
        self._cmd_buf.clear()
        self._addr = 0
        self._mode = "idle"
        self._id_bytes = b""
        self._id_idx = 0
        self.read_bytes_count = 0
        self.commands_seen.clear()

    def set_cs(self, asserted: bool) -> None:
        if not asserted:
            self._cmd_buf.clear()
            self._mode = "idle"
            self._id_bytes = b""
            self._id_idx = 0

    def xfer_byte(self, tx_byte: int) -> int:
        b = tx_byte & 0xFF
        if self._mode == "read":
            val = self.data[self._addr % self.size]
            self._addr = (self._addr + 1) % self.size
            self.read_bytes_count += 1
            return val
        if self._mode == "status":
            return self._id_bytes[0] if self._id_bytes else 0x00
        if self._mode == "id":
            if self._id_idx < len(self._id_bytes):
                val = self._id_bytes[self._id_idx]
                self._id_idx += 1
                return val
            return 0xFF

        self._cmd_buf.append(b)
        op = self._cmd_buf[0]
        if op == 0x05 and len(self._cmd_buf) == 1:
            # RDSR1: Status Register-1 = 0x00 (not busy / WIP=0)
            self._mode = "status"
            self._id_bytes = b"\x00"
            self._id_idx = 0
            return 0x00
        if op == 0x35 and len(self._cmd_buf) == 1:
            # RDSR2: Status Register-2 = 0x00
            self._mode = "status"
            self._id_bytes = b"\x00"
            self._id_idx = 0
            return 0x00
        if op == 0x15 and len(self._cmd_buf) == 1:
            # RDSR3: operator-reported W25Q32JV read 0x15 = 0x6060
            self._mode = "status"
            self._id_bytes = b"\x60"
            self._id_idx = 0
            return 0x00
        if op == 0x03 and len(self._cmd_buf) == 4:
            self._addr = (self._cmd_buf[1] << 16) | (self._cmd_buf[2] << 8) | self._cmd_buf[3]
            self._mode = "read"
            self.commands_seen.append(f"READ 0x{self._addr:06X}")
            return 0x00
        if op == 0x9F and len(self._cmd_buf) == 1:
            self._mode = "id"
            self._id_bytes = b"\xEF\x40\x16"
            self._id_idx = 0
            self.commands_seen.append("JEDEC_ID 0x9F")
            return 0x00
        if op == 0x90 and len(self._cmd_buf) == 4:
            self._mode = "id"
            self._id_bytes = b"\xEF\x15"
            self._id_idx = 0
            self.commands_seen.append("MFG_ID 0x90")
            return 0x00
        if op == 0xAB and len(self._cmd_buf) == 4:
            self._mode = "id"
            self._id_bytes = b"\x15"
            self._id_idx = 0
            self.commands_seen.append("DEV_ID 0xAB")
            return 0x00
        return 0xFF
