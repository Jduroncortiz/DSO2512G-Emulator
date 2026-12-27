"""Abstract CPU execution engine interface to allow future QEMU/Renode backends."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class RunResult:
    stop_reason: str
    stop_pc: int
    instructions_executed: int
    error: str = ""


class CpuEngine(ABC):
    """Interface implemented by concrete ARM926EJ-S execution backends."""

    @property
    @abstractmethod
    def engine_name(self) -> str:
        raise NotImplementedError

    @abstractmethod
    def map_ram(self, base: int, size: int, perms: str = "rwx") -> None:
        raise NotImplementedError

    @abstractmethod
    def map_mmio(self, base: int, size: int) -> None:
        raise NotImplementedError

    @abstractmethod
    def write_mem(self, addr: int, data: bytes) -> None:
        raise NotImplementedError

    @abstractmethod
    def read_mem(self, addr: int, size: int) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def read_registers(self) -> dict[str, int]:
        raise NotImplementedError

    @abstractmethod
    def set_pc(self, addr: int) -> None:
        raise NotImplementedError

    @abstractmethod
    def set_cpsr(self, value: int) -> None:
        raise NotImplementedError

    @abstractmethod
    def set_reg(self, name: str, value: int) -> None:
        raise NotImplementedError

    @abstractmethod
    def run(self, *, max_instructions: int, record_disasm: bool = False) -> RunResult:
        raise NotImplementedError

    @abstractmethod
    def step(self) -> RunResult:
        raise NotImplementedError

    @abstractmethod
    def request_stop(self) -> None:
        raise NotImplementedError
