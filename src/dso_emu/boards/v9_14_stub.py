"""DSO2512G PCB V9.14/V9.15 placeholder board profile.

Prevents V10-specific assumptions from leaking into core emulator architecture.
Not implemented in EMU-01; planned for future milestone after V10 baseline stabilizes.
"""

from .base import BoardProfile, MemoryRegion

V9_14_PROFILE_STUB = BoardProfile(
    name="v9.14",
    hwid_byte=2,
    stock_version="V1.3.0C",
    implemented=False,
    dram_base=0x80000000,
    dram_size=0x02000000,
    sram_base=0x00000000,
    sram_size=0x00010000,
    console_uart_index=2,
    fpga_spi_index=1,
    fpga_spi_endianness="little",  # V9 little-endian per documented comparative findings
    lcd_gpio_port="PD1-PD8, PD18/PD19/PD21 (reference only; not implemented)",
    shift_chain_pins="PD9/PD10/PD11 (reference only; not implemented)",
    memory_regions=(
        MemoryRegion("SRAM/VECTORS", 0x00000000, 0x00010000, "rwx", "Low SRAM / exception vectors"),
        MemoryRegion("DRAM", 0x80000000, 0x02000000, "rwx", "32 MiB SDRAM"),
    ),
    notes="Placeholder profile for architectural compatibility only. Not executable in EMU-01.",
)
