"""Verify CLI --gui option forwarding to launch_gui (EMU-05-R1)."""

from __future__ import annotations

from unittest.mock import patch

import dso_emu.__main__ as cli


def test_gui_cli_forwards_runtime_options() -> None:
    captured: dict[str, object] = {}

    def fake_launch_gui(**kwargs: object) -> None:
        captured.update(kwargs)

    with patch("dso_emu.gui.app.launch_gui", fake_launch_gui):
        rc = cli.main(
            [
                "dummy.bin",
                "--sha256",
                "abc123",
                "--nor-flash",
                "nor.bin",
                "--permissive-mmio",
                "--trace-level",
                "off",
                "--signal",
                "dc",
                "--gui",
            ]
        )

    assert rc == 0
    assert captured["initial_firmware"] == "dummy.bin"
    assert captured["nor_flash_path"] == "nor.bin"
    assert captured["strict_mmio"] is False
    assert captured["trace_level"] == "off"
    assert captured["signal"] == "dc"
    assert captured["expected_sha256"] == "abc123"


def test_gui_cli_defaults_strict_mmio() -> None:
    captured: dict[str, object] = {}

    def fake_launch_gui(**kwargs: object) -> None:
        captured.update(kwargs)

    with patch("dso_emu.gui.app.launch_gui", fake_launch_gui):
        rc = cli.main(["dummy.bin", "--gui"])

    assert rc == 0
    assert captured["strict_mmio"] is True
    assert captured["trace_level"] == "full"
    assert captured["signal"] == "sine"
