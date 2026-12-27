"""CLI and GUI entry point for DSO2512G-Emulator (EMU-02)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dso_emu.boards import BOARD_PROFILES
from dso_emu.machine import EmulatorMachine
from dso_emu.signals.sources import DcSignalSource, SineSignalSource


def _parse_int(value: str) -> int:
    return int(value, 0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dso-emu",
        description="DSO2512G Allwinner F1C100s ARM926EJ-S Firmware Emulator (EMU-02)",
    )
    parser.add_argument("firmware", nargs="?", help="Path to local ARM firmware binary (.bin or .elf)")
    parser.add_argument("--gui", action="store_true", help="Launch desktop instrument & debugger interface")
    parser.add_argument("--board", default="v10.1.1-iii", choices=sorted(BOARD_PROFILES.keys()))
    parser.add_argument("--base", type=_parse_int, default=None, help="Load base address for raw .bin (default: 0x80000000)")
    parser.add_argument("--entry", type=_parse_int, default=None, help="Override entry point PC")
    parser.add_argument("--sha256", default=None, help="Verify loaded firmware against expected SHA-256")
    parser.add_argument("--nor-flash", default=None, help="Optional local 4 MiB SPI0 NOR flash image (blank 0xFF if omitted)")
    parser.add_argument("--signal", choices=["sine", "dc"], default="sine", help="Virtual FPGA signal source")
    parser.add_argument("--max-insns", type=int, default=200_000, help="Bounded instruction execution limit")
    parser.add_argument("--breakpoint", type=_parse_int, action="append", default=[], help="Stop at address (repeatable)")
    parser.add_argument("--trace-level", choices=["full", "uart-only", "off"], default="full", help="MMIO trace detail level")
    parser.add_argument("--permissive-mmio", action="store_true", help="Log unmapped/unsupported MMIO instead of halting immediately")
    parser.add_argument("--trace-json", default=None, help="Export execution trace as JSON")
    parser.add_argument("--trace-txt", default=None, help="Export execution trace as human-readable text")
    parser.add_argument("--screenshot", default=None, help="Save firmware-generated 320x240 LCD framebuffer as PPM")
    parser.add_argument("--disasm", action="store_true", help="Record instruction tail disassembly")
    args = parser.parse_args(argv)

    if args.gui:
        from dso_emu.gui.app import launch_gui

        launch_gui(
            initial_firmware=args.firmware,
            board_name=args.board,
            nor_flash_path=args.nor_flash,
            strict_mmio=not args.permissive_mmio,
            trace_level=args.trace_level,
            signal=args.signal,
            expected_sha256=args.sha256,
        )
        return 0

    if not args.firmware:
        parser.error("firmware path is required in CLI mode (or pass --gui)")

    sig = DcSignalSource(160, 96) if args.signal == "dc" else SineSignalSource()
    emu = EmulatorMachine(
        board_name=args.board,
        strict_mmio=not args.permissive_mmio,
        trace_level=args.trace_level,
        nor_flash_path=args.nor_flash,
        signal_source=sig,
    )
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
    print(f"NOR Flash: {emu.nor_flash.source}")
    print(f"Signal   : {args.signal}")
    print(f"Trace lvl: {args.trace_level}")

    res = emu.run(max_instructions=args.max_insns, record_disasm=args.disasm)
    perf = emu.perf_stats()
    lcd = emu.lcd.stats()
    print(f"Stopped  : {res.stop_reason} at PC=0x{res.stop_pc:08X} after {emu.cpu.total_instructions} insns")
    if res.error:
        print(f"Detail   : {res.error}")
    print(
        f"Perf     : {perf['wall_s']} s | {perf['insns_per_sec']} insns/s | "
        f"{perf['mmio_total']} MMIO ({perf['mmio_per_sec']}/s)"
    )
    print(
        f"LCD      : cmds={lcd['cmd_count']} data={lcd['data_count']} "
        f"pixels={lcd['pixel_writes']} non_black={lcd['non_black_pixels']} "
        f"frames={lcd['frame_updates']} disp_on={lcd['display_on']}"
    )
    print(f"NOR reads: {emu.nor_flash.read_bytes_count} B | cmds={emu.nor_flash.commands_seen[:8]}")
    print(f"FPGA     : burst_bytes={emu.fpga.burst_bytes_served} | log_entries={len(emu.fpga.access_log)}")
    if emu.fpga.access_log:
        for line in emu.fpga.access_log[:12]:
            print(f"  {line}")

    uart = emu.tracer.uart_output
    if uart:
        print("--- UART Output ---")
        print(uart)
    else:
        print("--- UART Output --- (none)")

    if args.screenshot:
        sp = emu.lcd.export_ppm(args.screenshot)
        print(f"Saved LCD screenshot: {sp}")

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
