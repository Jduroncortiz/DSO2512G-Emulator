"""Virtual GPIO bit-banged LCD controller and 320x240 RGB565 framebuffer.

Protocol derived strictly from `DSO2512G-Firmware/v10_firmware/boards/v10_pcb1011/board_lcd.c`
and `shared_f1c100s/src/lcd_ctrl.c` (S: 0x80015220 cmd, 0x80015250 data, 0x80015284 pixel):
- PD0..PD7 (`0x0FF`): 8-bit parallel data bus
- PD8 (`0x100`): WR strobe (rising edge latches bus byte while CS is low)
- PD9 (`0x200`): RS (0 = command, 1 = data)
- PD10 (`0x400`): CS (active low)
- Supported commands: 0x01 SWRESET, 0x11 SLPOUT, 0x28 DISPOFF, 0x29 DISPON,
  0x2A CASET, 0x2B PASET, 0x2C RAMWR, 0x36 MADCTL, 0x3A COLMOD.
"""

from __future__ import annotations

from pathlib import Path

LCD_W = 320
LCD_H = 240

DATA_MASK = 0x0FF
WR_BIT = 0x100
RS_BIT = 0x200
CS_BIT = 0x400


class VirtualLcdController:
    """Decodes real firmware PD_DAT GPIO writes into a 320x240 RGB565 framebuffer."""

    def __init__(self, width: int = LCD_W, height: int = LCD_H) -> None:
        self.width = width
        self.height = height
        self.reset()

    def reset(self) -> None:
        # RGB565 stored as 16-bit ints (row-major)
        self.fb = [0] * (self.width * self.height)
        self._prev_pd = WR_BIT | RS_BIT | CS_BIT
        self.cmd: int = 0
        self._param_buf = bytearray()
        self.x0 = 0
        self.y0 = 0
        self.x1 = self.width - 1
        self.y1 = self.height - 1
        self.cx = 0
        self.cy = 0
        self._hi_byte: int | None = None
        self.madctl: int = 0
        self.colmod: int = 0x55
        self.display_on: bool = False
        self.sleep_out: bool = False
        self.dirty: bool = True

        # Telemetry
        self.cmd_count = 0
        self.data_count = 0
        self.pixel_writes = 0
        self.frame_updates = 0
        self.init_cmds_seen: list[int] = []

    def on_pd_write(self, val: int) -> None:
        prev = self._prev_pd
        self._prev_pd = val

        # Rising edge of WR while CS is asserted (low)
        if not (val & CS_BIT) and (val & WR_BIT) and not (prev & WR_BIT):
            bus_byte = val & DATA_MASK
            if val & RS_BIT:
                self._on_data(bus_byte)
            else:
                self._on_cmd(bus_byte)

    def _on_cmd(self, cmd: int) -> None:
        self.cmd = cmd
        self.cmd_count += 1
        self._param_buf.clear()
        self._hi_byte = None
        if len(self.init_cmds_seen) < 256:
            self.init_cmds_seen.append(cmd)

        if cmd == 0x01:  # SWRESET
            self.display_on = False
            self.sleep_out = False
        elif cmd == 0x11:  # SLPOUT
            self.sleep_out = True
        elif cmd == 0x28:  # DISPOFF
            self.display_on = False
        elif cmd == 0x29:  # DISPON
            self.display_on = True
        elif cmd == 0x2C:  # RAMWR: reset cursor to top-left of active window
            self.cx = self.x0
            self.cy = self.y0

    def _on_data(self, byte_val: int) -> None:
        self.data_count += 1
        cmd = self.cmd

        if cmd == 0x2C:  # RAMWR: big-endian RGB565 pixel stream
            if self._hi_byte is None:
                self._hi_byte = byte_val
                return
            pixel = (self._hi_byte << 8) | byte_val
            self._hi_byte = None

            if 0 <= self.cx < self.width and 0 <= self.cy < self.height:
                self.fb[self.cy * self.width + self.cx] = pixel
                self.dirty = True
            self.pixel_writes += 1

            self.cx += 1
            if self.cx > self.x1:
                self.cx = self.x0
                self.cy += 1
                if self.cy > self.y1:
                    self.cy = self.y0
                    self.frame_updates += 1
            return

        self._param_buf.append(byte_val)
        if cmd == 0x2A and len(self._param_buf) == 4:
            self.x0 = (self._param_buf[0] << 8) | self._param_buf[1]
            self.x1 = (self._param_buf[2] << 8) | self._param_buf[3]
            self.cx = self.x0
        elif cmd == 0x2B and len(self._param_buf) == 4:
            self.y0 = (self._param_buf[0] << 8) | self._param_buf[1]
            self.y1 = (self._param_buf[2] << 8) | self._param_buf[3]
            self.cy = self.y0
        elif cmd == 0x36 and len(self._param_buf) == 1:
            self.madctl = self._param_buf[0]
        elif cmd == 0x3A and len(self._param_buf) == 1:
            self.colmod = self._param_buf[0]

    def to_rgb888(self) -> bytes:
        """Convert RGB565 framebuffer to tightly packed RGB888 bytes."""
        out = bytearray(self.width * self.height * 3)
        idx = 0
        for px in self.fb:
            r5 = (px >> 11) & 0x1F
            g6 = (px >> 5) & 0x3F
            b5 = px & 0x1F
            out[idx] = (r5 << 3) | (r5 >> 2)
            out[idx + 1] = (g6 << 2) | (g6 >> 4)
            out[idx + 2] = (b5 << 3) | (b5 >> 2)
            idx += 3
        return bytes(out)

    def to_ppm_bytes(self) -> bytes:
        """Export framebuffer as binary PPM (P6) — natively supported by Tkinter PhotoImage!"""
        header = f"P6\n{self.width} {self.height}\n255\n".encode("ascii")
        return header + self.to_rgb888()

    def export_ppm(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(self.to_ppm_bytes())
        return p

    def stats(self) -> dict[str, int | bool]:
        non_black = sum(1 for px in self.fb if px != 0)
        return {
            "width": self.width,
            "height": self.height,
            "cmd_count": self.cmd_count,
            "data_count": self.data_count,
            "pixel_writes": self.pixel_writes,
            "frame_updates": self.frame_updates,
            "non_black_pixels": non_black,
            "display_on": self.display_on,
            "sleep_out": self.sleep_out,
        }
