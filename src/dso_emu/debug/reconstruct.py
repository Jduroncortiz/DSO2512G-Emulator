"""Practical firmware reconstruction & comparison helpers (EMU-07).

Reuses the existing emulator machine, signal-source interface, and RGB888 LCD
framebuffer without building a separate IDE.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from dso_emu.signals.sources import SignalSource


@dataclass(frozen=True)
class FunctionEvent:
    seq: int
    kind: str  # "ENTER" | "EXIT"
    addr: int
    name: str
    lr: int
    r0: int


class FunctionCallTracer:
    """Bounded function entry/exit recorder keyed by ARM instruction address."""

    def __init__(self, symbols: dict[int, str] | None = None, *, max_events: int = 2000) -> None:
        self.symbols: dict[int, str] = {int(k): str(v) for k, v in (symbols or {}).items()}
        self.max_events = max_events
        self.events: list[FunctionEvent] = []
        self._active_returns: dict[int, str] = {}
        self._seq = 0

    def reset(self) -> None:
        self.events.clear()
        self._active_returns.clear()
        self._seq = 0

    def _append(self, kind: str, addr: int, lr: int, r0: int, name: str) -> None:
        self._seq += 1
        if len(self.events) >= self.max_events:
            self.events.pop(0)
        self.events.append(FunctionEvent(self._seq, kind, addr, name, lr, r0))

    def observe(self, pc: int, lr: int, r0: int) -> None:
        if pc in self.symbols:
            name = self.symbols[pc]
            self._append("ENTER", pc, lr, r0, name)
            self._active_returns[lr & ~1] = name
        elif pc in self._active_returns:
            name = self._active_returns.pop(pc)
            self._append("EXIT", pc, lr, r0, name)

    def to_list(self) -> list[dict[str, object]]:
        return [asdict(e) for e in self.events]


class ReplaySignalSource(SignalSource):
    """Exact raw 8-bit ADC buffer replay for deterministic original vs reconstructed runs."""

    def __init__(self, ch1: bytes, ch2: bytes | None = None) -> None:
        if not ch1:
            raise ValueError("ch1 replay buffer must not be empty")
        self.ch1 = bytes(ch1)
        self.ch2 = bytes(ch2) if ch2 is not None and len(ch2) > 0 else bytes([128]) * len(self.ch1)

    def sample_block(self, channel: int, start_index: int, count: int) -> bytes:
        buf = self.ch1 if channel == 0 else self.ch2
        n = len(buf)
        return bytes(buf[(start_index + i) % n] for i in range(max(0, count)))


def dump_memory_region(machine: object, addr: int, size: int, out_path: str | Path) -> Path:
    """Dump a selected RAM region to raw binary + companion JSON metadata."""
    data = machine.read_memory(addr, size)  # type: ignore[attr-defined]
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    meta = {
        "address": f"0x{addr:08X}",
        "size_bytes": len(data),
        "firmware": machine.firmware.to_metadata_dict() if getattr(machine, "firmware", None) else None,
        "instructions": machine.cpu.total_instructions,  # type: ignore[attr-defined]
    }
    p.with_suffix(p.suffix + ".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return p


def compare_framebuffers(
    rgb_a: bytes,
    rgb_b: bytes,
    *,
    width: int = 320,
    height: int = 240,
) -> dict[str, object]:
    """Compare two RGB888 framebuffers pixel-by-pixel."""
    expected = width * height * 3
    if len(rgb_a) != expected or len(rgb_b) != expected:
        raise ValueError(f"Expected {expected} RGB888 bytes per framebuffer")

    diff_pixels = 0
    min_x, min_y = width, height
    max_x, max_y = -1, -1
    for y in range(height):
        row_off = y * width * 3
        for x in range(width):
            i = row_off + x * 3
            if rgb_a[i] != rgb_b[i] or rgb_a[i + 1] != rgb_b[i + 1] or rgb_a[i + 2] != rgb_b[i + 2]:
                diff_pixels += 1
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y

    total = width * height
    bbox = (min_x, min_y, max_x, max_y) if diff_pixels else None
    return {
        "total_pixels": total,
        "diff_pixels": diff_pixels,
        "diff_ratio": round(diff_pixels / total, 6),
        "exact_match": diff_pixels == 0,
        "bbox": bbox,
    }


def compare_function_runs(original: dict[str, object], reconstructed: dict[str, object]) -> dict[str, object]:
    """Summarize scalar/register/buffer differences between original and reconstructed runs."""
    all_keys = sorted(set(original.keys()) | set(reconstructed.keys()))
    diffs: dict[str, dict[str, object]] = {}
    for k in all_keys:
        va = original.get(k)
        vb = reconstructed.get(k)
        if va != vb:
            diffs[k] = {"original": va, "reconstructed": vb}
    return {
        "match": len(diffs) == 0,
        "diff_count": len(diffs),
        "diffs": diffs,
    }
