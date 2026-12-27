"""High-level EmulatorMachine orchestrator wiring board profile, SoC bus, FPGA, loader, and CPU."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from dso_emu.boards import BOARD_PROFILES, V10_1_1_III_PROFILE, BoardProfile
from dso_emu.bus.memory_bus import MemoryBus
from dso_emu.cpu.base import RunResult
from dso_emu.cpu.unicorn_arm import UnicornArmEngine
from dso_emu.debug.tracer import ExecutionTracer, TraceExport
from dso_emu.fpga.v10_fpga import V10FpgaModel
from dso_emu.loader.firmware_loader import FirmwareImage, load_firmware
from dso_emu.soc.f1c100s import build_f1c100s_bus


# Documented native application entry CPSR (SVC mode 0x13, IRQ+FIQ masked = 0xD3)
ENTRY_CPSR_SVC_MASKED = 0x000000D3


class EmulatorMachine:
    """Self-contained DSO2512G emulator instance."""

    def __init__(
        self,
        board_name: str = V10_1_1_III_PROFILE.name,
        *,
        strict_mmio: bool = True,
        max_mmio_events: int = 50_000,
    ) -> None:
        if board_name not in BOARD_PROFILES:
            raise ValueError(f"Unknown board profile '{board_name}'. Available: {list(BOARD_PROFILES)}")
        profile: BoardProfile = BOARD_PROFILES[board_name]
        if not profile.implemented:
            raise NotImplementedError(
                f"Board profile '{board_name}' is a placeholder only and is not yet implemented in EMU-01."
            )

        self.board: BoardProfile = profile
        self.tracer = ExecutionTracer(max_mmio_events=max_mmio_events)
        self.bus = MemoryBus(self.tracer, strict_mmio=strict_mmio)
        self.fpga = V10FpgaModel(endianness=profile.fpga_spi_endianness)
        self.devices = build_f1c100s_bus(
            self.bus,
            fpga_model=self.fpga,
            on_console_tx=self.tracer.record_uart_byte,
            console_uart_index=profile.console_uart_index,
        )
        self.cpu = UnicornArmEngine(self.bus, self.tracer)
        self.firmware: Optional[FirmwareImage] = None
        self.last_result: Optional[RunResult] = None
        self._init_memory_map()

    def _init_memory_map(self) -> None:
        for region in self.board.memory_regions:
            self.cpu.map_ram(region.base, region.size, region.perms)
        # Register a single 4 MiB MMIO window covering F1C100s peripherals (0x01C00000..0x01FFFFFF)
        # Every address inside that range dispatches through MemoryBus; unmodeled sub-ranges
        # are explicitly reported as UNMAPPED_READ / UNMAPPED_WRITE.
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
        self.fpga.reset()
        self.cpu.total_instructions = 0
        self.last_result = None

        # Zero low SRAM/vector region and loaded DRAM image window before rewriting segments
        if self.firmware is not None:
            for seg in self.firmware.segments:
                self.cpu.write_mem(seg.paddr, seg.data)
                if seg.memsz > len(seg.data):
                    self.cpu.write_mem(seg.paddr + len(seg.data), b"\x00" * (seg.memsz - len(seg.data)))
            self.cpu.set_cpsr(ENTRY_CPSR_SVC_MASKED)
            # Clear general registers to deterministic zero state
            for r in range(13):
                self.cpu.set_reg(f"R{r}", 0)
            self.cpu.set_reg("SP", self.board.dram_base + 0x40000)
            self.cpu.set_reg("LR", 0xFFFFFFFC)
            self.cpu.set_pc(self.firmware.entry_point)

    def run(self, max_instructions: int = 200_000, *, record_disasm: bool = False) -> RunResult:
        if self.firmware is None:
            raise RuntimeError("No firmware loaded")
        res = self.cpu.run(max_instructions=max_instructions, record_disasm=record_disasm)
        self.last_result = res
        return res

    def step(self) -> RunResult:
        if self.firmware is None:
            raise RuntimeError("No firmware loaded")
        res = self.cpu.step()
        self.last_result = res
        return res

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
