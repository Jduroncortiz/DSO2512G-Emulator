"""Allwinner F1C100s platform bus assembly (EMU-02)."""

from __future__ import annotations

from typing import Callable

from dso_emu.bus.memory_bus import MemoryBus
from dso_emu.display.lcd_controller import VirtualLcdController
from dso_emu.fpga.v10_fpga import V10FpgaModel
from dso_emu.input.front_panel import VirtualFrontPanel
from dso_emu.soc.intc import IRQ_USB_OTG, IntcPeripheral
from dso_emu.soc.peripherals import (
    CcuPeripheral,
    LradcPeripheral,
    PioPeripheral,
    PwmPeripheral,
    SpiPeripheral,
    TimerWatchdogPeripheral,
    Uart16550Peripheral,
)
from dso_emu.soc.spi_nor import SpiNorFlashModel
from dso_emu.soc.usb_musb import SramCtrlPeripheral, UsbMusbPeripheral


def build_f1c100s_bus(
    bus: MemoryBus,
    *,
    fpga_model: V10FpgaModel | None = None,
    nor_flash: SpiNorFlashModel | None = None,
    lcd: VirtualLcdController | None = None,
    panel: VirtualFrontPanel | None = None,
    on_console_tx: Callable[[int], None] | None = None,
    console_uart_index: int = 2,
) -> dict[str, object]:
    """Register documented F1C100s peripheral blocks on the memory bus."""

    def _on_pd_write(val: int) -> None:
        if lcd is not None:
            lcd.on_pd_write(val)
        if panel is not None:
            panel.on_pd_write(val)

    sram_ctrl = SramCtrlPeripheral()
    ccu = CcuPeripheral()
    pio = PioPeripheral(
        on_pd_write=_on_pd_write,
        pd_in_provider=panel.pd_row_bits if panel is not None else None,
        pe_in_provider=panel.pe_bits if panel is not None else None,
    )
    tmr = TimerWatchdogPeripheral()
    pwm = PwmPeripheral()
    lradc = LradcPeripheral()
    spi0 = SpiPeripheral(0, slave=nor_flash)
    spi1 = SpiPeripheral(1, slave=fpga_model)
    uart0 = Uart16550Peripheral(0, on_tx=on_console_tx if console_uart_index == 0 else None)
    uart1 = Uart16550Peripheral(1, on_tx=on_console_tx if console_uart_index == 1 else None)
    uart2 = Uart16550Peripheral(2, on_tx=on_console_tx if console_uart_index == 2 else None)
    intc = IntcPeripheral()

    def _on_usb_irq(asserted: bool) -> None:
        if asserted:
            intc.raise_irq(IRQ_USB_OTG)
        else:
            intc.clear_irq(IRQ_USB_OTG)

    musb = UsbMusbPeripheral(on_irq_change=_on_usb_irq)

    for dev in (sram_ctrl, ccu, intc, pio, tmr, pwm, lradc, spi0, spi1, uart0, uart1, uart2, musb):
        bus.register(dev)

    return {
        "sram_ctrl": sram_ctrl,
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
