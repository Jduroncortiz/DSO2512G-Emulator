"""Execution tracing, breakpoints, and reproducible trace export."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class MmioEvent:
    """Single memory-mapped peripheral access or fault event."""

    seq: int
    pc: int
    op: str  # "READ" | "WRITE" | "UNMAPPED_READ" | "UNMAPPED_WRITE" | "UNSUPPORTED"
    addr: int
    size: int
    value: int
    peripheral: str
    register: str
    classification: str  # "S" | "R" | "I" | "SIMPLIFIED" | "UNIMPLEMENTED"
    note: str = ""

    def format_line(self) -> str:
        val_fmt = f"0x{self.value:0{self.size * 2}X}"
        suffix = f"  # {self.note}" if self.note else ""
        return (
            f"[{self.seq:06d}] PC=0x{self.pc:08X} {self.op:<14s} "
            f"0x{self.addr:08X} ({self.size}B) = {val_fmt} "
            f"[{self.peripheral}.{self.register} | {self.classification}]{suffix}"
        )


@dataclass
class TraceExport:
    """Full reproducible execution trace snapshot."""

    firmware: dict
    board_profile: str
    engine: str
    stop_reason: str
    stop_pc: int
    instructions_executed: int
    uart_output: str
    milestones_seen: list[str] = field(default_factory=list)
    unsupported_events: list[dict] = field(default_factory=list)
    final_registers: dict[str, str] = field(default_factory=dict)
    mmio_events: list[dict] = field(default_factory=list)
    instruction_tail: list[str] = field(default_factory=list)


class ExecutionTracer:
    """Bounded, deterministic execution and MMIO tracer."""

    def __init__(
        self,
        max_mmio_events: int = 50_000,
        max_insn_tail: int = 200,
        trace_level: str = "full",
    ) -> None:
        self.max_mmio_events = max_mmio_events
        self.max_insn_tail = max_insn_tail
        self.trace_level = trace_level  # "full" | "uart-only" | "off"
        self.breakpoints: set[int] = set()
        self.mmio_events: list[MmioEvent] = []
        self.dropped_mmio_events: int = 0
        self.total_mmio_count: int = 0
        self.unsupported_events: list[MmioEvent] = []
        self.instruction_tail: list[str] = []
        self._seq = 0
        self._uart_chunks: list[str] = []

    def reset(self) -> None:
        self.mmio_events.clear()
        self.dropped_mmio_events = 0
        self.total_mmio_count = 0
        self.unsupported_events.clear()
        self.instruction_tail.clear()
        self._seq = 0
        self._uart_chunks.clear()

    def add_breakpoint(self, addr: int) -> None:
        self.breakpoints.add(addr & 0xFFFFFFFF)

    def remove_breakpoint(self, addr: int) -> None:
        self.breakpoints.discard(addr & 0xFFFFFFFF)

    def clear_breakpoints(self) -> None:
        self.breakpoints.clear()

    def record_mmio(
        self,
        *,
        pc: int,
        op: str,
        addr: int,
        size: int,
        value: int,
        peripheral: str,
        register: str,
        classification: str,
        note: str = "",
    ) -> MmioEvent | None:
        self.total_mmio_count += 1
        is_fault = op in ("UNMAPPED_READ", "UNMAPPED_WRITE", "UNSUPPORTED")
        if self.trace_level != "full" and not is_fault:
            return None
        self._seq += 1
        evt = MmioEvent(
            seq=self._seq,
            pc=pc & 0xFFFFFFFF,
            op=op,
            addr=addr & 0xFFFFFFFF,
            size=size,
            value=value & ((1 << (size * 8)) - 1) if size in (1, 2, 4, 8) else value,
            peripheral=peripheral,
            register=register,
            classification=classification,
            note=note,
        )
        if len(self.mmio_events) < self.max_mmio_events:
            self.mmio_events.append(evt)
        else:
            self.dropped_mmio_events += 1
        if is_fault:
            self.unsupported_events.append(evt)
        return evt

    def record_insn(self, pc: int, disasm: str) -> None:
        line = f"0x{pc:08X}: {disasm}"
        self.instruction_tail.append(line)
        if len(self.instruction_tail) > self.max_insn_tail:
            del self.instruction_tail[0]

    def record_uart_byte(self, byte_val: int) -> None:
        ch = chr(byte_val) if 32 <= byte_val < 127 or byte_val in (9, 10, 13) else f"\\x{byte_val:02x}"
        self._uart_chunks.append(ch)

    @property
    def uart_output(self) -> str:
        return "".join(self._uart_chunks)

    def parse_milestones(self) -> list[str]:
        found: list[str] = []
        for line in self.uart_output.splitlines():
            s = line.strip()
            if s.startswith("MS "):
                found.append(s)
        return found

    def build_export(
        self,
        *,
        firmware_meta: dict,
        board_profile: str,
        engine: str,
        stop_reason: str,
        stop_pc: int,
        instructions_executed: int,
        registers: dict[str, int],
    ) -> TraceExport:
        return TraceExport(
            firmware=firmware_meta,
            board_profile=board_profile,
            engine=engine,
            stop_reason=stop_reason,
            stop_pc=stop_pc,
            instructions_executed=instructions_executed,
            uart_output=self.uart_output,
            milestones_seen=self.parse_milestones(),
            unsupported_events=[asdict(e) for e in self.unsupported_events],
            final_registers={k: f"0x{v:08X}" for k, v in registers.items()},
            mmio_events=[asdict(e) for e in self.mmio_events],
            instruction_tail=list(self.instruction_tail),
        )

    def export_json(self, path: str | Path, trace: TraceExport) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = asdict(trace)
        payload["stop_pc"] = f"0x{trace.stop_pc:08X}"
        payload["dropped_mmio_events"] = self.dropped_mmio_events
        p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return p

    def export_text(self, path: str | Path, trace: TraceExport) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            "=== DSO2512G-Emulator Execution Trace ===",
            f"Board profile : {trace.board_profile}",
            f"Engine        : {trace.engine}",
            f"Firmware      : {trace.firmware.get('filename')} ({trace.firmware.get('format')})",
            f"SHA-256       : {trace.firmware.get('sha256')}",
            f"Entry         : {trace.firmware.get('entry_point')}",
            f"Instructions  : {trace.instructions_executed}",
            f"Stop PC       : 0x{trace.stop_pc:08X}",
            f"Stop reason   : {trace.stop_reason}",
            "",
            "--- UART Output ---",
            trace.uart_output if trace.uart_output else "(none)",
            "",
            "--- Milestones Seen ---",
            *(trace.milestones_seen if trace.milestones_seen else ["(none)"]),
            "",
            "--- Final Registers ---",
            *[f"{k:<5s} = {v}" for k, v in trace.final_registers.items()],
            "",
            f"--- MMIO Events ({len(self.mmio_events)} recorded, {self.dropped_mmio_events} dropped) ---",
            *[e.format_line() for e in self.mmio_events],
            "",
            f"--- Instruction Tail (last {len(trace.instruction_tail)}) ---",
            *trace.instruction_tail,
        ]
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return p
