"""DSO2512G PCB V10.1.1-III board profile (active EMU-01 target).

Derived strictly from documented public analysis in `DSO2512G-Firmware`:
- `docs/HARDWARE_ARCHITECTURE.md`
- `v10_firmware/boards/v10_pcb1011/board_pins.h`
- `v10_firmware/targets/v10_app/v10_app.ld`
- `v10_firmware/docs/BOOT_PATHS.md`
"""

from .base import BoardProfile, MemoryRegion

V10_1_1_III_PROFILE = BoardProfile(
    name="v10.1.1-iii",
    hwid_byte=3,
    stock_version="V2.0.5-III",
    implemented=True,
    dram_base=0x80000000,
    dram_size=0x02000000,  # 32 MiB SDRAM (S)
    sram_base=0x00000000,
    sram_size=0x00010000,  # Low exception vector page / BROM-visible SRAM (64 KiB mapped)
    console_uart_index=2,  # UART2 on PD13/PD14 (S)
    fpga_spi_index=1,      # SPI1 on PE7-PE10 (S)
    fpga_spi_endianness="big",  # V10 big-endian FPGA reads (S)
    lcd_gpio_port="PD0-PD10 (bit-bang 8-bit: WR=PD8, RS=PD9, CS=PD10)",
    shift_chain_pins="PD17=DATA, PD18=LATCH, PD19=CLK (rows PD11/PD12, mod PE11)",
    memory_regions=(
        MemoryRegion("SRAM/VECTORS", 0x00000000, 0x00010000, "rwx", "ARM exception vectors at 0x0 (plat_vectors_install) & low SRAM"),
        MemoryRegion("DRAM", 0x80000000, 0x02000000, "rwx", "32 MiB SDRAM; boot0 loads app body at 0x80000000 (S)"),
    ),
    notes=(
        "Active EMU-01 target. Assumes boot0 has already initialized DRAM before jumping "
        "to 0x80000000 in SVC mode (per documented Strategy A / boot0 handover)."
    ),
)
