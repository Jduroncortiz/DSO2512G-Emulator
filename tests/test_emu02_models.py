"""Targeted tests for EMU-02 models: MUSB, SPI0 NOR, Virtual LCD, Front Panel, FPGA burst."""

import pytest

from dso_emu.bus import MemoryBus, UnmappedAccessError
from dso_emu.debug import ExecutionTracer
from dso_emu.display import VirtualLcdController
from dso_emu.fpga import V10FpgaModel
from dso_emu.input import VirtualFrontPanel
from dso_emu.signals import DcSignalSource, SineSignalSource
from dso_emu.soc.spi_nor import SpiNorFlashModel
from dso_emu.soc.usb_musb import SramCtrlPeripheral, UsbMusbPeripheral


def test_usb_musb_documented_disconnected_and_strict_fault() -> None:
    tracer = ExecutionTracer()
    bus = MemoryBus(tracer, strict_mmio=True)
    bus.register(SramCtrlPeripheral())
    bus.register(UsbMusbPeripheral())

    # PHYCTL 32-bit read, byte write
    bus.handle_write(0x01C13410, 1, 0x81, 0x80001000)
    assert bus.handle_read(0x01C13410, 4, 0x80001004) == 0x81
    # Disconnected: HSMODE bit 4 stays 0 even if written
    bus.handle_write(0x01C13040, 1, 0x70, 0x80001008)
    assert (bus.handle_read(0x01C13040, 1, 0x8000100C) & 0x10) == 0
    # Undocumented offset still raises explicit error
    with pytest.raises(UnmappedAccessError):
        bus.handle_read(0x01C137FC, 4, 0x80001010)


def test_spi_nor_jedec_id_and_read() -> None:
    nor = SpiNorFlashModel(size=4096)
    nor.data[0x100:0x104] = b"TEST"

    nor.set_cs(True)
    nor.xfer_byte(0x9F)
    jedec = bytes(nor.xfer_byte(0) for _ in range(3))
    nor.set_cs(False)
    assert jedec == b"\xEF\x40\x16"

    nor.set_cs(True)
    for b in (0x03, 0x00, 0x01, 0x00):
        nor.xfer_byte(b)
    got = bytes(nor.xfer_byte(0) for _ in range(4))
    nor.set_cs(False)
    assert got == b"TEST"


def test_virtual_lcd_bitbang_decodes_rgb565_pixel() -> None:
    lcd = VirtualLcdController()

    def _cmd(c: int) -> None:
        lcd.on_pd_write(c)              # CS=0, RS=0, WR=0
        lcd.on_pd_write(c | 0x100)      # WR rising edge
        lcd.on_pd_write(c | 0x700)      # RS=1, CS=1

    def _data(d: int) -> None:
        lcd.on_pd_write(d | 0x200)      # CS=0, RS=1, WR=0
        lcd.on_pd_write(d | 0x300)      # WR rising edge
        lcd.on_pd_write(d | 0x700)      # CS=1

    _cmd(0x2A)
    for b in (0, 5, 0, 5):
        _data(b)
    _cmd(0x2B)
    for b in (0, 10, 0, 10):
        _data(b)
    _cmd(0x2C)
    _data(0xF8)  # RGB565 pure red high byte
    _data(0x00)  # RGB565 pure red low byte

    assert lcd.fb[10 * 320 + 5] == 0xF800
    assert lcd.pixel_writes == 1
    assert lcd.stats()["non_black_pixels"] == 1


def test_front_panel_shift_chain_and_rows() -> None:
    panel = VirtualFrontPanel()
    panel.set_key(2, True)  # row 1, step 0 (bit 0 low)
    panel.set_pe11(True)
    assert panel.pd_row_bits() == 0x800  # idle detection via kp_any()
    assert panel.pe_bits() == 0x800

    # Shift 24-bit word low-byte first, MSB first within each byte (matches fe_shift_out())
    word = 0x0000FE
    for by in range(3):
        b = (word >> (by * 8)) & 0xFF
        for bit in range(8):
            d = 0x20000 if (b & (0x80 >> bit)) else 0
            panel.on_pd_write(d)            # CLK low
            panel.on_pd_write(d | 0x80000)  # CLK rising edge
    panel.on_pd_write(0x40000)              # LATCH rising edge
    assert ((panel.latched_word >> 16) & 0xFF) == 0xFE
    assert panel.pd_row_bits() == 0x800

    # Verify non-matching column bit keeps row inactive
    panel.pressed_codes = {3}  # step 1 (bit 1 = 1 in 0xFE)
    assert panel.pd_row_bits() == 0


def test_fpga_burst_streams_signal_source() -> None:
    def _cmd_init(f: V10FpgaModel) -> None:
        f.set_cs(True)
        for b in (0x01, 0x00, 0x00, 0x00, 0x01):
            f.xfer_byte(b)
        f.set_cs(False)

    fpga = V10FpgaModel(signal_source=DcSignalSource(ch1_code=180, ch2_code=90))
    _cmd_init(fpga)
    fpga.set_cs(True)
    fpga.xfer_byte(0x8A)  # reg 0x0A | 0x80 burst read
    samples = bytes(fpga.xfer_byte(0) for _ in range(16))
    fpga.set_cs(False)
    assert samples == bytes([180]) * 16
    assert fpga.burst_bytes_served == 16

    fpga_sine = V10FpgaModel(signal_source=SineSignalSource())
    _cmd_init(fpga_sine)
    fpga_sine.set_cs(True)
    fpga_sine.xfer_byte(0x8A)
    sine_samples = bytes(fpga_sine.xfer_byte(0) for _ in range(256))
    fpga_sine.set_cs(False)
    assert max(sine_samples) > 150 and min(sine_samples) < 110
