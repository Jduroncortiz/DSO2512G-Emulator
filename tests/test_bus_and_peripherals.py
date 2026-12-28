"""Tests for peripheral bus, F1C100s models, FPGA big-endian protocol, and strict fault reporting."""

import pytest

from dso_emu.bus import MemoryBus, UnmappedAccessError
from dso_emu.debug import ExecutionTracer
from dso_emu.fpga import V10FpgaModel
from dso_emu.soc import build_f1c100s_bus


def _make_bus(*, strict: bool = True):
    tracer = ExecutionTracer()
    bus = MemoryBus(tracer, strict_mmio=strict)
    fpga = V10FpgaModel(endianness="big")
    devs = build_f1c100s_bus(bus, fpga_model=fpga, on_console_tx=tracer.record_uart_byte, console_uart_index=2)
    return bus, tracer, fpga, devs


def test_ccu_pll_lock_model_is_tagged_simplified() -> None:
    bus, tracer, _, _ = _make_bus()
    bus.handle_write(0x01C20000, 4, 0x80001000, 0x80000100)
    val = bus.handle_read(0x01C20000, 4, 0x80000104)
    assert val & 0x10000000
    assert tracer.mmio_events[-1].classification == "SIMPLIFIED"


def test_uart2_tx_captures_output() -> None:
    bus, tracer, _, _ = _make_bus()
    for ch in b"DSO!\n":
        lsr = bus.handle_read(0x01C25814, 4, 0x80000200)
        assert lsr & 0x20
        bus.handle_write(0x01C25800, 4, ch, 0x80000204)
    assert tracer.uart_output == "DSO!\n"


def test_fpga_v10_big_endian_write_read_roundtrip() -> None:
    fpga = V10FpgaModel(endianness="big")
    # Write reg 0x11 = 0x00123456 (stock WAVE_DUTY_CTRL self-test pattern)
    fpga.set_cs(True)
    for b in (0x11, 0x00, 0x12, 0x34, 0x56):
        fpga.xfer_byte(b)
    fpga.set_cs(False)

    # Read back reg 0x11 (0x91 = 0x11 | 0x80)
    fpga.set_cs(True)
    fpga.xfer_byte(0x91)
    rx = bytes(fpga.xfer_byte(0x00) for _ in range(4))
    fpga.set_cs(False)
    assert rx == b"\x00\x12\x34\x56"


def test_unmapped_mmio_raises_in_strict_mode() -> None:
    bus, tracer, _, _ = _make_bus(strict=True)
    with pytest.raises(UnmappedAccessError):
        bus.handle_read(0x01C99999, 4, 0x80000300)
    assert len(tracer.unsupported_events) == 1
    assert tracer.unsupported_events[0].op == "UNMAPPED_READ"


def test_intc_enable_pending_vector_and_w1c() -> None:
    bus, _, _, devs = _make_bus(strict=True)
    intc = devs["intc"]
    # Initially no vector pending
    assert bus.handle_read(0x01C20400, 4, 0x80000400) == 0
    # Enable IRQ 26 (USB OTG) and raise it
    bus.handle_write(0x01C20420, 4, 1 << 26, 0x80000404)
    intc.raise_irq(26)  # type: ignore[attr-defined]
    assert bus.handle_read(0x01C20400, 4, 0x80000408) == 26 * 4
    # Masking hides it from vector
    bus.handle_write(0x01C20430, 4, 1 << 26, 0x8000040C)
    assert bus.handle_read(0x01C20400, 4, 0x80000410) == 0
    # Unmask + W1C pending clears it
    bus.handle_write(0x01C20430, 4, 0, 0x80000414)
    bus.handle_write(0x01C20410, 4, 1 << 26, 0x80000418)
    assert bus.handle_read(0x01C20400, 4, 0x8000041C) == 0
    # Undocumented offset still faults strictly
    with pytest.raises(UnmappedAccessError, match="INTC"):
        bus.handle_read(0x01C204FC, 4, 0x80000420)
