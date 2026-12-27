"""Allwinner F1C100s platform bus assembly."""

from __future__ import annotations

from typing import Callable

from dso_emu.bus.memory_bus import MemoryBus
from dso_emu.fpga.v10_fpga import V10FpgaModel
from dso_emu.soc.peripherals import (
    CcuPeripheral,
    LradcPeripheral,
    PioPeripheral,
    PwmPeripheral,
    SpiPeripheral,
    TimerWatchdogPeripheral,
    Uart16550Peripheral,
    UnsupportedPeripheralStub,
)


def build_f1c100s_bus(
    bus: MemoryBus,
    *,
    fpga_model: V10FpgaModel | None = None,
    on_console_tx: Callable[[int], None] | None = None,
    console_uart_index: int = 2,
) -> dict[str, object]:
    """Register documented F1C100s peripheral blocks on the memory bus.

    Returns a dictionary of instantiated devices for inspection/UI access.
    """
    ccu = CcuPeripheral()
    pio = PioPeripheral()
    tmr = TimerWatchdogPeripheral()
    pwm = PwmPeripheral()
    lradc = LradcPeripheral()
    spi0 = SpiPeripheral(0, slave=None)  # SPI0 NOR flash not yet modeled in EMU-01
    spi1 = SpiPeripheral(1, slave=fpga_model)
    uart0 = Uart16550Peripheral(0, on_tx=on_console_tx if console_uart_index == 0 else None)
    uart1 = Uart16550Peripheral(1, on_tx=on_console_tx if console_uart_index == 1 else None)
    uart2 = Uart16550Peripheral(2, on_tx=on_console_tx if console_uart_index == 2 else None)

    intc = UnsupportedPeripheralStub(
        "INTC", 0x01C20400, 0x400, "Interrupt controller not modeled in EMU-01 (planned EMU-02)"
    )
    musb = UnsupportedPeripheralStub(
        "USB_MUSB", 0x01C13000, 0x1000, "MUSB OTG controller not modeled in EMU-01 (planned EMU-02)"
    )

    for dev in (ccu, intc, pio, tmr, pwm, lradc, spi0, spi1, uart0, uart1, uart2, musb):
        bus.register(dev)

    return {
        "ccu": ccu,
        "intc": intc,
        "pio": pio,
        "tmr": tmr,
        "pwm": pwm,
        "lradc": lradc,
        "spi0": spi0,
        "spi1": spi1,
        "uart0": uart0,
        "uart1": uart1,
        "uart2": uart2,
        "musb": musb,
    }
