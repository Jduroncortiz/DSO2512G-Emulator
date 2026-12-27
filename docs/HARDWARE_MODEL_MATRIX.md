# Hardware-Model Coverage Matrix (EMU-02, V10.1.1-III)

Evidence tags: **S** stock-binary fact · **R** reconstructed · **I** inferred · **SIMPLIFIED** deliberate simplification (tagged in traces) · **UNIMPLEMENTED** explicit fault in strict mode.

| Block / Region | Address Range | EMU-02 Status | Classification | Notes |
|---|---|---|---|---|
| SRAM / Vectors | `0x00000000–0x0000FFFF` | Modeled (64 KiB) | S | Holds `plat_vectors_install()` table. |
| SDRAM | `0x80000000–0x81FFFFFF` | Modeled (32 MiB) | S | Flat boot0 handover image region. |
| `SRAM_CTRL` | `0x01C00000–0x01C000FF` | Modeled (`CTRL0`/`CTRL1`) | S | USB SRAM routing (`usb_musb_init`). Undocumented offsets fault. |
| CCU | `0x01C20000–0x01C203FF` | Modeled (incl. `USBPHY_CFG`) | S / SIMPLIFIED | Instant PLL lock bit 28 model. |
| INTC | `0x01C20400–0x01C207FF` | Stubbed | UNIMPLEMENTED | Raises explicit fault in strict mode. |
| PIO (PA–PF) | `0x01C20800–0x01C20BFF` | Modeled + LCD/Panel hooks | S / I | `PD_DAT` feeds LCD bit-bang + shift chain; `PD11/PD12` & `PE11` read live buttons. |
| Timer 1 & WDOG | `0x01C20C00–0x01C20FFF` | Modeled | S / SIMPLIFIED | Self-clear reload; deterministic `-300` tick/read countdown. |
| PWM (CH0/CH1) | `0x01C21000–0x01C213FF` | Modeled | S / SIMPLIFIED | CH1 busy bit 29 clear (ready). |
| LRADC | `0x01C23400–0x01C237FF` | Modeled | S / SIMPLIFIED | `DATA0` returns 0 (no physical battery). |
| UART0 / 1 / 2 | `0x01C25000–0x01C25BFF` | Modeled | S / SIMPLIFIED | TX captured; `LSR=0x60`. |
| SPI0 (NOR Flash) | `0x01C05000–0x01C05FFF` | Modeled + `SpiNorFlashModel` | S / SIMPLIFIED | Blank `0xFF` W25Q32JV default or local file; `0x03`, `0x9F`, `0x90`, `0xAB`. |
| SPI1 (FPGA Link) | `0x01C06000–0x01C06FFF` | Modeled + `V10FpgaModel` | S / SIMPLIFIED | Big-endian reg R/W + `0x8A` burst port. |
| FPGA Acquisition | via SPI1 | Partial | S / I / UNIMPLEMENTED | Reg `0x11` self-test passes; `0x8A` streams `Dc/SineSignalSource`. `REG_0x12` trigger-ready semantics unmodeled. |
| USB MUSB OTG | `0x01C13000–0x01C13FFF` | Modeled (disconnected/idle) | S / SIMPLIFIED | Byte/halfword/word regs (`ISCR`, `PHYCTL`, `POWER`, banked EP regs); `HSMODE=0`, no IRQ; undocumented offsets fault. |
| LCD Controller | via `PD0–PD10` | Modeled (320×240 RGB565) | S | Decodes `0x2A`/`0x2B`/`0x2C`/`0x36`/`0x3A`/`0x11`/`0x29`/`0x28`/`0x01`. Live Instrument View + PNG/PPM export. |
| Front Panel Keys | via `PD11/12/17/18/19`, `PE11` | Modeled (provisional IDs) | S | 24-bit shift-chain decoder + row matrix + modifier. |
| Board Profile V9.14 | `boards/v9_14_stub.py` | Placeholder | UNIMPLEMENTED | Rejected cleanly at startup. |
