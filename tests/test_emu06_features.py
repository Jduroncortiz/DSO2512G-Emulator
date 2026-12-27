"""Unit tests for EMU-06 channel enable/disable and local profile loader."""

from __future__ import annotations

import json
from pathlib import Path

from dso_emu.profiles import load_local_profiles
from dso_emu.signals.sources import ChannelConfig, DualChannelSignalLab


def test_channel_enable_disable_returns_center_code() -> None:
    lab = DualChannelSignalLab(
        ch1=ChannelConfig(waveform="sine", cycles_per_1000=4.0, vpp_codes=128.0, offset_codes=128.0, enabled=False),
        ch2=ChannelConfig(waveform="dc", cycles_per_1000=0.0, vpp_codes=0.0, offset_codes=200.0, enabled=True),
    )
    ch1 = lab.sample_block(0, 0, 16)
    ch2 = lab.sample_block(1, 0, 16)
    assert ch1 == bytes([128]) * 16
    assert ch2 == bytes([200]) * 16


def test_load_local_profiles_reads_json(tmp_path: Path) -> None:
    cfg = tmp_path / "local" / "profiles.json"
    cfg.parent.mkdir(parents=True)
    cfg.write_text(
        json.dumps(
            {
                "profiles": [
                    {
                        "name": "Test FW",
                        "firmware_path": "fw.bin",
                        "permissive_mmio": True,
                        "trace_level": "uart-only",
                        "signal": "dc",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    profiles = load_local_profiles(tmp_path)
    assert len(profiles) == 1
    assert profiles[0].name == "Test FW"
    assert profiles[0].permissive_mmio is True
    assert profiles[0].signal == "dc"


def test_load_local_profiles_missing_returns_empty(tmp_path: Path) -> None:
    assert load_local_profiles(tmp_path) == []
