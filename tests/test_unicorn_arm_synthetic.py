"""End-to-end ARM926EJ-S execution test using real ARM machine code (no proprietary firmware)."""

import struct
from pathlib import Path

from dso_emu.machine import EmulatorMachine


def _arm_words(*words: int) -> bytes:
    return struct.pack(f"<{len(words)}I", *words)


def test_executes_real_arm_instructions_uart_and_unmapped_trap(tmp_path: Path) -> None:
    # Small hand-assembled ARM program:
    #   ldr r0, =0x01C20CB0      (WDOG_CTRL)
    #   ldr r1, =0x14AF          (watchdog feed key)
    #   str r1, [r0]
    #   ldr r0, =0x01C25800      (UART2 THR)
    #   mov r1, #'A'
    #   str r1, [r0]
    #   ldr r0, =0x01C13000      (USB_MUSB — unimplemented stub)
    #   ldr r2, [r0]             (should halt cleanly with UNSUPPORTED_MMIO_READ)
    #   b .
    code = _arm_words(
        0xE59F001C,  # 0x00: ldr r0, [pc, #0x1C] -> 0x08+0x1C = 0x24 (WDOG_CTRL)
        0xE59F101C,  # 0x04: ldr r1, [pc, #0x1C] -> 0x0C+0x1C = 0x28 (0x14AF)
        0xE5801000,  # 0x08: str r1, [r0]
        0xE59F0018,  # 0x0C: ldr r0, [pc, #0x18] -> 0x14+0x18 = 0x2C (UART2 THR)
        0xE3A01041,  # 0x10: mov r1, #'A'
        0xE5801000,  # 0x14: str r1, [r0]
        0xE59F0010,  # 0x18: ldr r0, [pc, #0x10] -> 0x20+0x10 = 0x30 (USB_MUSB)
        0xE5902000,  # 0x1C: ldr r2, [r0]
        0xEAFFFFFE,  # 0x20: b .
        0x01C20CB0,  # 0x24: literal: WDOG_CTRL
        0x000014AF,  # 0x28: literal: feed key
        0x01C25800,  # 0x2C: literal: UART2 THR
        0x01C204FC,  # 0x30: literal: undocumented INTC offset (must fault strictly)
    )
    fw = tmp_path / "synthetic_arm.bin"
    fw.write_bytes(code)

    emu = EmulatorMachine(board_name="v10.1.1-iii", strict_mmio=True)
    emu.load(fw)
    res = emu.run(max_instructions=100, record_disasm=True)

    assert res.stop_reason == "UNSUPPORTED_MMIO_READ"
    assert emu.tracer.uart_output == "A"
    assert emu.cpu.total_instructions >= 7
    assert any(e.peripheral == "TMR_WDOG" and e.value == 0x14AF for e in emu.tracer.mmio_events)
    assert any(e.peripheral == "INTC" and e.op == "UNSUPPORTED" for e in emu.tracer.unsupported_events)
