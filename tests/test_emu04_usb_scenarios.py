"""Targeted EMU-04 tests for FIFO-backed UsbMusbPeripheral, VirtualUsbHost, and scenarios."""

import json
import struct
from pathlib import Path

from dso_emu.bus import MemoryBus
from dso_emu.debug import ExecutionTracer
from dso_emu.scenarios import ScenarioSpec
from dso_emu.soc.usb_musb import UsbMusbPeripheral
from dso_emu.usb import VirtualUsbHost


def test_musb_ep0_and_bulk_fifo_roundtrip() -> None:
    tracer = ExecutionTracer()
    bus = MemoryBus(tracer, strict_mmio=True)
    musb = UsbMusbPeripheral()
    bus.register(musb)

    # Host resets bus -> RESET flag (0x04) set and HSMODE asserted on POWER read
    musb.host_bus_reset(high_speed=True)
    assert bus.handle_read(0x01C1304C, 1, 0x80000000) & 0x04
    assert bus.handle_read(0x01C13040, 1, 0x80000000) & 0x10

    # Host queues EP0 SETUP packet
    setup = struct.pack("<BBHHH", 0x80, 0x06, 0x0100, 0, 18)
    musb.host_send_packet(0, setup)
    bus.handle_write(0x01C13042, 1, 0, 0x80000000)  # INDEX=0
    assert bus.handle_read(0x01C13082, 2, 0x80000000) & 0x01  # RXPKTRDY
    assert bus.handle_read(0x01C13088, 2, 0x80000000) == 8    # COUNT0

    # Device sends reply on bulk EP1 IN
    bus.handle_write(0x01C13042, 1, 1, 0x80000000)  # INDEX=1
    for b in b"#OK\n":
        bus.handle_write(0x01C13004, 1, b, 0x80000000)
    bus.handle_write(0x01C13082, 2, 0x0001, 0x80000000)  # TXPKTRDY
    host = VirtualUsbHost(musb)
    assert host.drain_rx() == "#OK\n"


def test_scenario_spec_loads_json(tmp_path: Path) -> None:
    p = tmp_path / "test_scen.json"
    p.write_text(
        json.dumps(
            {
                "name": "unit_sine",
                "description": "test",
                "ch1": {"waveform": "sine", "vpp_codes": 100.0},
                "max_insns": 1000,
                "usb_commands": ["#VER"],
            }
        ),
        encoding="utf-8",
    )
    spec = ScenarioSpec.from_json(p)
    assert spec.name == "unit_sine"
    assert spec.max_insns == 1000
    assert spec.usb_commands == ["#VER"]
