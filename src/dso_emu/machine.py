"""High-level EmulatorMachine orchestrator wiring board, SoC, LCD, front panel, NOR, FPGA, and CPU."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from dso_emu.boards import BOARD_PROFILES, V10_1_1_III_PROFILE, BoardProfile
from dso_emu.bus.memory_bus import MemoryBus
from dso_emu.cpu.base import RunResult
from dso_emu.cpu.unicorn_arm import UnicornArmEngine
from dso_emu.debug.tracer import ExecutionTracer, TraceExport
from dso_emu.display.lcd_controller import VirtualLcdController
from dso_emu.fpga.v10_fpga import V10FpgaModel
from dso_emu.input.front_panel import VirtualFrontPanel
from dso_emu.loader.firmware_loader import FirmwareImage, load_firmware
from dso_emu.signals.sources import DcSignalSource, SignalSource, SineSignalSource
from dso_emu.soc.f1c100s import build_f1c100s_bus
from dso_emu.soc.spi_nor import SpiNorFlashModel

# Documented native application entry CPSR (SVC mode 0x13, IRQ+FIQ masked = 0xD3)
ENTRY_CPSR_SVC_MASKED = 0x000000D3


class EmulatorMachine:
    """Self-contained DSO2512G emulator instance (EMU-02)."""

    def __init__(
        self,
        board_name: str = V10_1_1_III_PROFILE.name,
        *,
        strict_mmio: bool = True,
        max_mmio_events: int = 50_000,
        trace_level: str = "full",
        nor_flash_path: str | Path | None = None,
        signal_source: SignalSource | None = None,
    ) -> None:
        if board_name not in BOARD_PROFILES:
            raise ValueError(f"Unknown board profile '{board_name}'. Available: {list(BOARD_PROFILES)}")
        profile: BoardProfile = BOARD_PROFILES[board_name]
        if not profile.implemented:
            raise NotImplementedError(
                f"Board profile '{board_name}' is a placeholder only and is not yet implemented."
            )

        self.board: BoardProfile = profile
        self.tracer = ExecutionTracer(max_mmio_events=max_mmio_events, trace_level=trace_level)
        self.bus = MemoryBus(self.tracer, strict_mmio=strict_mmio)
        self.lcd = VirtualLcdController()
        self.panel = VirtualFrontPanel()
        self.nor_flash = SpiNorFlashModel(nor_flash_path)
        self.signal_source: SignalSource = signal_source if signal_source is not None else SineSignalSource()
        self.fpga = V10FpgaModel(endianness=profile.fpga_spi_endianness, signal_source=self.signal_source)
        self.devices = build_f1c100s_bus(
            self.bus,
            fpga_model=self.fpga,
            nor_flash=self.nor_flash,
            lcd=self.lcd,
            panel=self.panel,
            on_console_tx=self.tracer.record_uart_byte,
            console_uart_index=profile.console_uart_index,
        )
        self.cpu = UnicornArmEngine(self.bus, self.tracer)
        self.cpu.intc = self.devices["intc"]  # type: ignore[assignment]
        self.firmware: Optional[FirmwareImage] = None
        self.last_result: Optional[RunResult] = None
        self.elapsed_wall_s: float = 0.0
        self._init_memory_map()

    def set_signal_source(self, mode: str) -> None:
        if mode == "dc":
            self.signal_source = DcSignalSource(ch1_code=160, ch2_code=96)
        else:
            self.signal_source = SineSignalSource()
        self.fpga.signal_source = self.signal_source

    def _init_memory_map(self) -> None:
        for region in self.board.memory_regions:
            self.cpu.map_ram(region.base, region.size, region.perms)
        # 4 MiB MMIO window covering F1C100s peripherals (0x01C00000..0x01FFFFFF)
        self.cpu.map_mmio(0x01C00000, 0x00400000)

    def load(
        self,
        path: str | Path,
        *,
        base_addr: Optional[int] = None,
        entry_point: Optional[int] = None,
        expected_sha256: Optional[str] = None,
    ) -> FirmwareImage:
        img = load_firmware(
            path,
            base_addr=self.board.dram_base if base_addr is None else base_addr,
            entry_point=entry_point,
            expected_sha256=expected_sha256,
        )
        self.firmware = img
        self.reset()
        return img

    def reset(self) -> None:
        self.tracer.reset()
        self.bus.reset()
        self.lcd.reset()
        self.panel.reset()
        self.nor_flash.reset()
        self.fpga.reset()
        self.cpu.total_instructions = 0
        self.elapsed_wall_s = 0.0
        self.last_result = None

        if self.firmware is not None:
            for seg in self.firmware.segments:
                self.cpu.write_mem(seg.paddr, seg.data)
                if seg.memsz > len(seg.data):
                    self.cpu.write_mem(seg.paddr + len(seg.data), b"\x00" * (seg.memsz - len(seg.data)))
            self.cpu.set_cpsr(ENTRY_CPSR_SVC_MASKED)
            for r in range(13):
                self.cpu.set_reg(f"R{r}", 0)
            self.cpu.set_reg("SP", self.board.dram_base + 0x40000)
            self.cpu.set_reg("LR", 0xFFFFFFFC)
            self.cpu.set_pc(self.firmware.entry_point)

    def run(self, max_instructions: int = 200_000, *, record_disasm: bool = False) -> RunResult:
        if self.firmware is None:
            raise RuntimeError("No firmware loaded")
        t0 = time.perf_counter()
        res = self.cpu.run(max_instructions=max_instructions, record_disasm=record_disasm)
        self.elapsed_wall_s += time.perf_counter() - t0
        self.last_result = res
        return res

    def step(self) -> RunResult:
        if self.firmware is None:
            raise RuntimeError("No firmware loaded")
        t0 = time.perf_counter()
        res = self.cpu.step()
        self.elapsed_wall_s += time.perf_counter() - t0
        self.last_result = res
        return res

    def perf_stats(self) -> dict[str, float | int]:
        dt = max(self.elapsed_wall_s, 1e-9)
        return {
            "instructions": self.cpu.total_instructions,
            "wall_s": round(self.elapsed_wall_s, 4),
            "insns_per_sec": round(self.cpu.total_instructions / dt, 1),
            "mmio_total": self.tracer.total_mmio_count,
            "mmio_per_sec": round(self.tracer.total_mmio_count / dt, 1),
            "lcd_frame_updates": self.lcd.frame_updates,
            "lcd_pixel_writes": self.lcd.pixel_writes,
            "fpga_burst_bytes": self.fpga.burst_bytes_served,
        }

    def read_memory(self, addr: int, size: int) -> bytes:
        return self.cpu.read_mem(addr, size)

    def registers(self) -> dict[str, int]:
        return self.cpu.read_registers()

    def build_trace(self) -> TraceExport:
        if self.firmware is None:
            raise RuntimeError("No firmware loaded")
        res = self.last_result or RunResult("NOT_STARTED", self.firmware.entry_point, 0)
        return self.tracer.build_export(
            firmware_meta=self.firmware.to_metadata_dict(),
            board_profile=self.board.name,
            engine=self.cpu.engine_name,
            stop_reason=res.stop_reason,
            stop_pc=res.stop_pc,
            instructions_executed=self.cpu.total_instructions,
            registers=self.registers(),
        )
