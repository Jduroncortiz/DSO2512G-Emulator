"""Abstract board profile separating PCB differences (V10 vs V9) from F1C100s SoC core."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MemoryRegion:
    name: str
    base: int
    size: int
    perms: str = "rwx"
    note: str = ""


@dataclass(frozen=True)
class BoardProfile:
    """Hardware revision profile for a DSO2512G PCB generation."""

    name: str
    hwid_byte: int
    stock_version: str
    implemented: bool
    dram_base: int
    dram_size: int
    sram_base: int
    sram_size: int
    console_uart_index: int
    fpga_spi_index: int
    fpga_spi_endianness: str  # "big" for V10, "little" for V9
    lcd_gpio_port: str
    shift_chain_pins: str
    memory_regions: tuple[MemoryRegion, ...]
    notes: str = ""
