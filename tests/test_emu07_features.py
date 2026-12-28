"""Unit tests for EMU-07 reconstruction helpers and INTC-to-USB IRQ wiring."""

from __future__ import annotations

from pathlib import Path

from dso_emu.debug.reconstruct import (
    FunctionCallTracer,
    ReplaySignalSource,
    compare_framebuffers,
    compare_function_runs,
    dump_memory_region,
)
from dso_emu.soc.intc import IRQ_USB_OTG, IntcPeripheral
from dso_emu.soc.usb_musb import UsbMusbPeripheral


def test_function_call_tracer_enter_exit() -> None:
    ft = FunctionCallTracer({0x80001000: "acq_step"})
    ft.observe(0x80001000, lr=0x80000204, r0=42)
    ft.observe(0x80000204, lr=0x80000204, r0=7)
    assert len(ft.events) == 2
    assert ft.events[0].kind == "ENTER" and ft.events[0].name == "acq_step" and ft.events[0].r0 == 42
    assert ft.events[1].kind == "EXIT" and ft.events[1].name == "acq_step" and ft.events[1].r0 == 7


def test_replay_signal_source_deterministic() -> None:
    rep = ReplaySignalSource(bytes([10, 20, 30]), bytes([200, 210]))
    assert rep.sample_block(0, 1, 5) == bytes([20, 30, 10, 20, 30])
    assert rep.sample_block(1, 0, 4) == bytes([200, 210, 200, 210])


def test_compare_framebuffers_exact_and_diff() -> None:
    a = bytes([0, 0, 0] * 16)
    b = bytearray(a)
    assert compare_framebuffers(a, bytes(b), width=4, height=4)["exact_match"] is True
    # Change pixel (2, 1)
    idx = (1 * 4 + 2) * 3
    b[idx] = 255
    res = compare_framebuffers(a, bytes(b), width=4, height=4)
    assert res["exact_match"] is False
    assert res["diff_pixels"] == 1
    assert res["bbox"] == (2, 1, 2, 1)


def test_compare_function_runs() -> None:
    res = compare_function_runs({"r0": 1, "vpp": 128}, {"r0": 1, "vpp": 126})
    assert res["match"] is False
    assert res["diff_count"] == 1
    assert res["diffs"]["vpp"] == {"original": 128, "reconstructed": 126}


def test_dump_memory_region(tmp_path: Path) -> None:
    class _FakeCpu:
        total_instructions = 1234

    class _FakeMachine:
        firmware = None
        cpu = _FakeCpu()

        def read_memory(self, addr: int, size: int) -> bytes:
            return bytes(range(size))

    out = dump_memory_region(_FakeMachine(), 0x80000000, 8, tmp_path / "dump.bin")
    assert out.read_bytes() == bytes(range(8))
    assert (tmp_path / "dump.bin.json").is_file()


def test_musb_raises_and_clears_intc_usb_irq() -> None:
    intc = IntcPeripheral()
    intc.enable[0] = 1 << IRQ_USB_OTG
    musb = UsbMusbPeripheral(on_irq_change=lambda on: intc.raise_irq(IRQ_USB_OTG) if on else intc.clear_irq(IRQ_USB_OTG))
    musb.write(0x50, 1, 0x04, 0)  # enable RESET IRQ
    musb.host_bus_reset(high_speed=True)
    assert intc.highest_pending_irq() == IRQ_USB_OTG
    musb.write(0x4C, 1, 0x04, 0)  # W1C RESET IRQ
    assert intc.highest_pending_irq() is None
