"""Peripheral bus and MMIO dispatch with explicit unsupported-access reporting."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

from dso_emu.debug.tracer import ExecutionTracer


class UnmappedAccessError(RuntimeError):
    """Raised when firmware accesses an unmapped or unsupported MMIO address in strict mode."""

    def __init__(self, op: str, addr: int, size: int, pc: int, reason: str = "") -> None:
        self.op = op
        self.addr = addr
        self.size = size
        self.pc = pc
        self.reason = reason
        msg = f"{op} at 0x{addr:08X} ({size}B) from PC=0x{pc:08X}"
        if reason:
            msg += f": {reason}"
        super().__init__(msg)


@dataclass(frozen=True)
class ReadResult:
    value: int
    register: str
    classification: str  # "S" | "R" | "I" | "SIMPLIFIED" | "UNIMPLEMENTED"
    note: str = ""
    unsupported: bool = False


@dataclass(frozen=True)
class WriteResult:
    register: str
    classification: str
    note: str = ""
    unsupported: bool = False


class PeripheralDevice(ABC):
    """Base interface for all memory-mapped peripheral models."""

    def __init__(self, name: str, base: int, size: int) -> None:
        self.name = name
        self.base = base
        self.size = size

    @property
    def end(self) -> int:
        return self.base + self.size - 1

    def contains(self, addr: int) -> bool:
        return self.base <= addr <= self.end

    @abstractmethod
    def reset(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def read(self, offset: int, size: int, pc: int) -> ReadResult:
        raise NotImplementedError

    @abstractmethod
    def write(self, offset: int, size: int, value: int, pc: int) -> WriteResult:
        raise NotImplementedError


class MemoryBus:
    """Dispatches MMIO accesses to registered peripheral models and logs every transaction."""

    def __init__(self, tracer: ExecutionTracer, *, strict_mmio: bool = True) -> None:
        self.tracer = tracer
        self.strict_mmio = strict_mmio
        self.devices: list[PeripheralDevice] = []
        self.last_error: Optional[UnmappedAccessError] = None

    def register(self, device: PeripheralDevice) -> None:
        for existing in self.devices:
            if not (device.end < existing.base or device.base > existing.end):
                raise ValueError(
                    f"Overlapping MMIO range: {device.name} "
                    f"(0x{device.base:08X}-0x{device.end:08X}) overlaps {existing.name} "
                    f"(0x{existing.base:08X}-0x{existing.end:08X})"
                )
        self.devices.append(device)

    def reset(self) -> None:
        self.last_error = None
        for dev in self.devices:
            dev.reset()

    def find_device(self, addr: int) -> Optional[PeripheralDevice]:
        for dev in self.devices:
            if dev.contains(addr):
                return dev
        return None

    def handle_read(self, addr: int, size: int, pc: int) -> int:
        dev = self.find_device(addr)
        if dev is None:
            self.tracer.record_mmio(
                pc=pc,
                op="UNMAPPED_READ",
                addr=addr,
                size=size,
                value=0,
                peripheral="UNMAPPED",
                register=f"+0x{addr:08X}",
                classification="UNIMPLEMENTED",
                note="No peripheral model registered for address",
            )
            err = UnmappedAccessError("UNMAPPED_READ", addr, size, pc, "no peripheral registered")
            self.last_error = err
            if self.strict_mmio:
                raise err
            return 0

        res = dev.read(addr - dev.base, size, pc)
        op = "UNSUPPORTED" if res.unsupported else "READ"
        self.tracer.record_mmio(
            pc=pc,
            op=op,
            addr=addr,
            size=size,
            value=res.value,
            peripheral=dev.name,
            register=res.register,
            classification=res.classification,
            note=res.note,
        )
        if res.unsupported and self.strict_mmio:
            err = UnmappedAccessError("UNSUPPORTED_READ", addr, size, pc, f"{dev.name}.{res.register}: {res.note}")
            self.last_error = err
            raise err
        return res.value

    def handle_write(self, addr: int, size: int, value: int, pc: int) -> None:
        dev = self.find_device(addr)
        if dev is None:
            self.tracer.record_mmio(
                pc=pc,
                op="UNMAPPED_WRITE",
                addr=addr,
                size=size,
                value=value,
                peripheral="UNMAPPED",
                register=f"+0x{addr:08X}",
                classification="UNIMPLEMENTED",
                note="No peripheral model registered for address",
            )
            err = UnmappedAccessError("UNMAPPED_WRITE", addr, size, pc, "no peripheral registered")
            self.last_error = err
            if self.strict_mmio:
                raise err
            return

        res = dev.write(addr - dev.base, size, value, pc)
        op = "UNSUPPORTED" if res.unsupported else "WRITE"
        self.tracer.record_mmio(
            pc=pc,
            op=op,
            addr=addr,
            size=size,
            value=value,
            peripheral=dev.name,
            register=res.register,
            classification=res.classification,
            note=res.note,
        )
        if res.unsupported and self.strict_mmio:
            err = UnmappedAccessError("UNSUPPORTED_WRITE", addr, size, pc, f"{dev.name}.{res.register}: {res.note}")
            self.last_error = err
            raise err
