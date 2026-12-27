"""CLI and GUI entry point for DSO2512G-Emulator."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dso_emu.boards import BOARD_PROFILES
from dso_emu.machine import EmulatorMachine


def _parse_int(value: str) -> int:
    return int(value, 0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dso-emu",
        description="DSO2512G Allwinner F1C100s ARM926EJ-S Firmware Emulator (EMU-01)",
    )
    parser.add_argument("firmware", nargs="?", help="Path to local ARM firmware binary (.bin or .elf)")
    parser.add_argument("--gui", action="store_true", help="Launch minimal desktop debugger interface")
    parser.add_argument("--board", default="v10.1.1-iii", choices=sorted(BOARD_PROFILES.keys()))
    parser.add_argument("--base", type=_parse_int, default=None, help="Load base address for raw .bin (default: 0x80000000)")
    parser.add_argument("--entry", type=_parse_int, default=None, help="Override entry point PC")
    parser.add_argument("--sha256", default=None, help="Verify loaded firmware against expected SHA-256")
    parser.add_argument("--max-insns", type=int, default=200_000, help="Bounded instruction execution limit")
    parser.add_argument("--breakpoint", type=_parse_int, action="append", default=[], help="Stop at address (repeatable)")
    parser.add_argument("--permissive-mmio", action="store_true", help="Log unmapped/unsupported MMIO instead of halting immediately")
    parser.add_argument("--trace-json", default=None, help="Export execution trace as JSON")
    parser.add_argument("--trace-txt", default=None, help="Export execution trace as human-readable text")
    parser.add_argument("--disasm", action="store_true", help="Record instruction tail disassembly")
    args = parser.parse_args(argv)

    if args.gui:
        from dso_emu.gui.app import launch_gui

        launch_gui(initial_firmware=args.firmware, board_name=args.board)
        return 0

    if not args.firmware:
        parser.error("firmware path is required in CLI mode (or pass --gui)")

    emu = EmulatorMachine(board_name=args.board, strict_mmio=not args.permissive_mmio)
    img = emu.load(
        args.firmware,
        base_addr=args.base,
        entry_point=args.entry,
        expected_sha256=args.sha256,
    )
    for bp in args.breakpoint:
        emu.tracer.add_breakpoint(bp)

    print(f"Engine   : {emu.cpu.engine_name}")
    print(f"Board    : {emu.board.name}")
    print(f"Firmware : {img.filename} ({img.format}, {img.size_bytes} B)")
    print(f"SHA-256  : {img.sha256}")
    print(f"Entry    : 0x{img.entry_point:08X}")
    for note in img.notes:
        print(f"Note     : {note}")

    res = emu.run(max_instructions=args.max_insns, record_disasm=args.disasm)
    print(f"Stopped  : {res.stop_reason} at PC=0x{res.stop_pc:08X} after {emu.cpu.total_instructions} insns")
    if res.error:
        print(f"Detail   : {res.error}")

    uart = emu.tracer.uart_output
    if uart:
        print("--- UART Output ---")
        print(uart)
    else:
        print("--- UART Output --- (none)")

    trace = emu.build_trace()
    if args.trace_json:
        p = emu.tracer.export_json(Path(args.trace_json), trace)
        print(f"Wrote JSON trace: {p}")
    if args.trace_txt:
        p = emu.tracer.export_text(Path(args.trace_txt), trace)
        print(f"Wrote text trace: {p}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
