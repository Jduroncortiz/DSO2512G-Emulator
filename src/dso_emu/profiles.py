"""Local firmware profile loader (EMU-06).

Reads optional operator-supplied profiles from gitignored `local/profiles.json`
so proprietary firmware paths never appear in tracked source code.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FirmwareProfile:
    name: str
    firmware_path: str
    expected_sha256: str | None = None
    nor_flash_path: str | None = None
    permissive_mmio: bool = False
    trace_level: str = "uart-only"
    signal: str = "sine"
    board: str = "v10.1.1-iii"


def load_local_profiles(repo_root: Path | None = None) -> list[FirmwareProfile]:
    """Load profiles from `local/profiles.json` if present; otherwise return empty list."""
    root = repo_root if repo_root is not None else Path(__file__).resolve().parents[2]
    cfg = root / "local" / "profiles.json"
    if not cfg.is_file():
        return []
    try:
        raw = json.loads(cfg.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    items = raw.get("profiles", []) if isinstance(raw, dict) else []
    profiles: list[FirmwareProfile] = []
    for entry in items:
        if not isinstance(entry, dict) or not entry.get("name") or not entry.get("firmware_path"):
            continue
        profiles.append(
            FirmwareProfile(
                name=str(entry["name"]),
                firmware_path=str(entry["firmware_path"]),
                expected_sha256=entry.get("expected_sha256"),
                nor_flash_path=entry.get("nor_flash_path"),
                permissive_mmio=bool(entry.get("permissive_mmio", False)),
                trace_level=str(entry.get("trace_level", "uart-only")),
                signal=str(entry.get("signal", "sine")),
                board=str(entry.get("board", "v10.1.1-iii")),
            )
        )
    return profiles
