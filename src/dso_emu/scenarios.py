"""Lightweight reproducible scenario schema & runner for real firmware execution."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dso_emu.machine import EmulatorMachine
from dso_emu.signals import ChannelConfig, DualChannelSignalLab


@dataclass
class KeyEventSpec:
    at_insn: int
    code: int  # 2..17 or -1 for PE11
    hold_insns: int = 2_000_000


@dataclass
class ScenarioSpec:
    name: str
    description: str
    board: str = "v10.1.1-iii"
    ch1: dict[str, Any] = field(default_factory=dict)
    ch2: dict[str, Any] = field(default_factory=dict)
    max_insns: int = 30_000_000
    trace_level: str = "uart-only"
    keys: list[KeyEventSpec] = field(default_factory=list)
    usb_commands: list[str] = field(default_factory=list)

    @classmethod
    def from_json(cls, path: str | Path) -> "ScenarioSpec":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        keys = [KeyEventSpec(**k) for k in data.get("keys", [])]
        return cls(
            name=data["name"],
            description=data.get("description", ""),
            board=data.get("board", "v10.1.1-iii"),
            ch1=data.get("ch1", {}),
            ch2=data.get("ch2", {}),
            max_insns=int(data.get("max_insns", 30_000_000)),
            trace_level=data.get("trace_level", "uart-only"),
            keys=keys,
            usb_commands=list(data.get("usb_commands", [])),
        )


def run_scenario(
    scenario: ScenarioSpec,
    firmware_path: str | Path,
    *,
    expected_sha256: str | None = None,
    screenshot_path: str | Path | None = None,
) -> dict[str, Any]:
    """Execute an unmodified firmware image under a reproducible scenario definition."""
    lab = DualChannelSignalLab(
        ch1=ChannelConfig(**scenario.ch1) if scenario.ch1 else ChannelConfig(),
        ch2=ChannelConfig(**scenario.ch2) if scenario.ch2 else ChannelConfig(),
    )
    emu = EmulatorMachine(
        board_name=scenario.board,
        strict_mmio=True,
        trace_level=scenario.trace_level,
        signal_source=lab,
    )
    img = emu.load(firmware_path, expected_sha256=expected_sha256)
    res = emu.run(max_instructions=scenario.max_insns, record_disasm=False)
    if screenshot_path is not None:
        emu.lcd.export_ppm(screenshot_path)
    return {
        "scenario": scenario.name,
        "firmware_sha256": img.sha256,
        "stop_reason": res.stop_reason,
        "perf": emu.perf_stats(),
        "fpga": emu.fpga.status_summary(),
        "lcd": emu.lcd.stats(),
        "uart": emu.tracer.uart_output,
    }
