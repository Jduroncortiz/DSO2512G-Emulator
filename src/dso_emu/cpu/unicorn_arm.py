"""Unicorn Engine ARM926EJ-S execution backend.

Uses Unicorn 2.x native `mmio_map` for deterministic, exact peripheral register hooks
and Capstone (when installed) for instruction disassembly in traces and debugger views.
"""

from __future__ import annotations

from typing import Optional

from unicorn import (
    UC_ARCH_ARM,
    UC_HOOK_CODE,
    UC_HOOK_INTR,
    UC_HOOK_MEM_FETCH_UNMAPPED,
    UC_HOOK_MEM_READ_UNMAPPED,
    UC_HOOK_MEM_WRITE_UNMAPPED,
    UC_MODE_ARM,
    UC_PROT_ALL,
    UC_PROT_EXEC,
    UC_PROT_READ,
    UC_PROT_WRITE,
    Uc,
    UcError,
)
from unicorn import arm_const

from dso_emu.bus.memory_bus import MemoryBus, UnmappedAccessError
from dso_emu.cpu.base import CpuEngine, RunResult
from dso_emu.debug.tracer import ExecutionTracer

try:
    from capstone import CS_ARCH_ARM, CS_MODE_ARM, Cs

    _CAPSTONE_AVAILABLE = True
except ImportError:
    _CAPSTONE_AVAILABLE = False


_REG_MAP: dict[str, int] = {
    "R0": arm_const.UC_ARM_REG_R0,
    "R1": arm_const.UC_ARM_REG_R1,
    "R2": arm_const.UC_ARM_REG_R2,
    "R3": arm_const.UC_ARM_REG_R3,
    "R4": arm_const.UC_ARM_REG_R4,
    "R5": arm_const.UC_ARM_REG_R5,
    "R6": arm_const.UC_ARM_REG_R6,
    "R7": arm_const.UC_ARM_REG_R7,
    "R8": arm_const.UC_ARM_REG_R8,
    "R9": arm_const.UC_ARM_REG_R9,
    "R10": arm_const.UC_ARM_REG_R10,
    "R11": arm_const.UC_ARM_REG_R11,
    "R12": arm_const.UC_ARM_REG_R12,
    "SP": arm_const.UC_ARM_REG_SP,
    "LR": arm_const.UC_ARM_REG_LR,
    "PC": arm_const.UC_ARM_REG_PC,
    "CPSR": arm_const.UC_ARM_REG_CPSR,
}


def _perms_to_uc(perms: str) -> int:
    if perms == "rwx":
        return UC_PROT_ALL
    p = 0
    if "r" in perms:
        p |= UC_PROT_READ
    if "w" in perms:
        p |= UC_PROT_WRITE
    if "x" in perms:
        p |= UC_PROT_EXEC
    return p


class UnicornArmEngine(CpuEngine):
    """ARM926EJ-S backend powered by Unicorn Engine."""

    def __init__(self, bus: MemoryBus, tracer: ExecutionTracer) -> None:
        self.bus = bus
        self.tracer = tracer
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        self._cpu_model = "default"
        # Select ARM926EJ-S CPU model if supported by this Unicorn build
        if hasattr(arm_const, "UC_CPU_ARM_926"):
            try:
                self.uc.ctl_set_cpu_model(arm_const.UC_CPU_ARM_926)
                self._cpu_model = "arm926"
            except UcError:
                self._cpu_model = "default-arm"

        self._cs = Cs(CS_ARCH_ARM, CS_MODE_ARM) if _CAPSTONE_AVAILABLE else None
        self.total_instructions = 0
        self._stop_reason = ""
        self._stop_error = ""
        self._stop_requested = False
        self._record_disasm = False
        self._mmio_regions: list[tuple[int, int]] = []
        self.intc = None  # optional IntcPeripheral for genuine CPSR-gated IRQ delivery
        self.function_tracer = None  # optional FunctionCallTracer
        self._irq_vector = 0x00000018
        self._install_hooks()

    @property
    def engine_name(self) -> str:
        import unicorn

        return f"unicorn-{unicorn.__version__} ({self._cpu_model})"

    def _install_hooks(self) -> None:
        self.uc.hook_add(UC_HOOK_CODE, self._on_code)
        self.uc.hook_add(UC_HOOK_INTR, self._on_intr)
        self.uc.hook_add(
            UC_HOOK_MEM_READ_UNMAPPED | UC_HOOK_MEM_WRITE_UNMAPPED | UC_HOOK_MEM_FETCH_UNMAPPED,
            self._on_unmapped,
        )

    def map_ram(self, base: int, size: int, perms: str = "rwx") -> None:
        self.uc.mem_map(base, size, _perms_to_uc(perms))

    def map_mmio(self, base: int, size: int) -> None:
        # Align to 4 KiB pages for Unicorn mmio_map
        aligned_base = base & ~0xFFF
        aligned_end = ((base + size - 1) | 0xFFF) + 1
        aligned_size = aligned_end - aligned_base

        def _mmio_read(_uc: Uc, offset: int, size_bytes: int, _ud: object) -> int:
            addr = aligned_base + offset
            pc = self.uc.reg_read(arm_const.UC_ARM_REG_PC)
            try:
                return self.bus.handle_read(addr, size_bytes, pc)
            except UnmappedAccessError as exc:
                self._stop_reason = "UNSUPPORTED_MMIO_READ"
                self._stop_error = str(exc)
                self.uc.emu_stop()
                return 0

        def _mmio_write(_uc: Uc, offset: int, size_bytes: int, value: int, _ud: object) -> None:
            addr = aligned_base + offset
            pc = self.uc.reg_read(arm_const.UC_ARM_REG_PC)
            try:
                self.bus.handle_write(addr, size_bytes, value, pc)
            except UnmappedAccessError as exc:
                self._stop_reason = "UNSUPPORTED_MMIO_WRITE"
                self._stop_error = str(exc)
                self.uc.emu_stop()

        self.uc.mmio_map(aligned_base, aligned_size, _mmio_read, None, _mmio_write, None)
        self._mmio_regions.append((aligned_base, aligned_size))

    def _on_code(self, uc: Uc, address: int, size: int, _ud: object) -> None:
        if self._stop_requested:
            self._stop_reason = "PAUSED"
            uc.emu_stop()
            return
        if address in self.tracer.breakpoints and self._allow_breakpoint:
            self._stop_reason = "BREAKPOINT"
            uc.emu_stop()
            return
        self._allow_breakpoint = True
        self.total_instructions += 1
        if self.function_tracer is not None:
            self.function_tracer.observe(
                address,
                int(uc.reg_read(arm_const.UC_ARM_REG_LR)),
                int(uc.reg_read(arm_const.UC_ARM_REG_R0)),
            )
        if self.intc is not None and (self.total_instructions & 0x1FF) == 0 and self.intc.has_pending_irq():
            cpsr = int(uc.reg_read(arm_const.UC_ARM_REG_CPSR))
            if (cpsr & 0x80) == 0:  # I-bit clear: firmware genuinely unmasked IRQs
                # Enter ARM IRQ mode (0x12), mask I-bit (0x80), save SPSR_irq and LR_irq = PC + 4
                new_cpsr = (cpsr & ~0x1F) | 0x12 | 0x80
                uc.reg_write(arm_const.UC_ARM_REG_CPSR, new_cpsr)
                uc.reg_write(arm_const.UC_ARM_REG_SPSR, cpsr)
                uc.reg_write(arm_const.UC_ARM_REG_LR, (address + 4) & 0xFFFFFFFF)
                uc.reg_write(arm_const.UC_ARM_REG_PC, self._irq_vector)
                self.intc.irq_delivery_count += 1
                return
        if self._record_disasm and self._cs is not None:
            try:
                code = bytes(uc.mem_read(address, size))
                insns = list(self._cs.disasm(code, address, count=1))
                dis = f"{insns[0].mnemonic} {insns[0].op_str}".strip() if insns else code.hex()
            except Exception:
                dis = "<unreadable>"
            self.tracer.record_insn(address, dis)

    def _on_intr(self, uc: Uc, intno: int, _ud: object) -> None:
        pc = uc.reg_read(arm_const.UC_ARM_REG_PC)
        self._stop_reason = f"CPU_EXCEPTION_INT_{intno}"
        self._stop_error = f"ARM exception/interrupt #{intno} at PC=0x{pc:08X}"
        self.tracer.record_mmio(
            pc=pc,
            op="UNSUPPORTED",
            addr=pc,
            size=4,
            value=intno,
            peripheral="CPU",
            register=f"EXCP_{intno}",
            classification="UNIMPLEMENTED",
            note=self._stop_error,
        )
        uc.emu_stop()

    def _on_unmapped(self, uc: Uc, access: int, address: int, size: int, value: int, _ud: object) -> bool:
        pc = uc.reg_read(arm_const.UC_ARM_REG_PC)
        op_map = {
            19: "UNMAPPED_READ",   # UC_MEM_READ_UNMAPPED
            20: "UNMAPPED_WRITE",  # UC_MEM_WRITE_UNMAPPED
            21: "UNMAPPED_FETCH",  # UC_MEM_FETCH_UNMAPPED
        }
        op = op_map.get(access, f"UNMAPPED_{access}")
        self.tracer.record_mmio(
            pc=pc,
            op=op if op != "UNMAPPED_FETCH" else "UNSUPPORTED",
            addr=address,
            size=size,
            value=value,
            peripheral="UNMAPPED",
            register=f"0x{address:08X}",
            classification="UNIMPLEMENTED",
            note=f"{op} during execution",
        )
        self._stop_reason = op
        self._stop_error = f"{op} at 0x{address:08X} ({size}B) from PC=0x{pc:08X}"
        return False

    def write_mem(self, addr: int, data: bytes) -> None:
        self.uc.mem_write(addr, data)

    def read_mem(self, addr: int, size: int) -> bytes:
        return bytes(self.uc.mem_read(addr, size))

    def read_registers(self) -> dict[str, int]:
        return {name: int(self.uc.reg_read(reg_id)) for name, reg_id in _REG_MAP.items()}

    def set_pc(self, addr: int) -> None:
        self.uc.reg_write(arm_const.UC_ARM_REG_PC, addr & 0xFFFFFFFF)

    def set_cpsr(self, value: int) -> None:
        self.uc.reg_write(arm_const.UC_ARM_REG_CPSR, value & 0xFFFFFFFF)

    def set_reg(self, name: str, value: int) -> None:
        key = name.upper()
        if key not in _REG_MAP:
            raise KeyError(f"Unknown ARM register: {name}")
        self.uc.reg_write(_REG_MAP[key], value & 0xFFFFFFFF)

    def request_stop(self) -> None:
        self._stop_requested = True
        self.uc.emu_stop()

    def run(self, *, max_instructions: int, record_disasm: bool = False) -> RunResult:
        self._stop_reason = ""
        self._stop_error = ""
        self._stop_requested = False
        self._record_disasm = record_disasm
        self._allow_breakpoint = False  # don't immediately re-trip on current PC when resuming
        start_total = self.total_instructions
        pc = int(self.uc.reg_read(arm_const.UC_ARM_REG_PC))
        try:
            self.uc.emu_start(pc, 0xFFFFFFFC, count=max_instructions)
        except UcError as exc:
            if not self._stop_reason:
                self._stop_reason = "UC_ERROR"
                self._stop_error = str(exc)
        end_pc = int(self.uc.reg_read(arm_const.UC_ARM_REG_PC))
        ran = self.total_instructions - start_total
        reason = self._stop_reason
        if not reason:
            reason = "STEP_LIMIT" if ran >= max_instructions else "HALTED"
        return RunResult(
            stop_reason=reason,
            stop_pc=end_pc,
            instructions_executed=ran,
            error=self._stop_error,
        )

    def step(self) -> RunResult:
        return self.run(max_instructions=1, record_disasm=True)
