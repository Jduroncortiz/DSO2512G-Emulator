# Hardware-Model Coverage Matrix (EMU-03, V10.1.1-III)

Evidence tags: **S** stock-binary fact · **R** reconstructed · **I** inferred · **SIMPLIFIED** deliberate simplification · **UNIMPLEMENTED** explicit fault in strict mode.

| Block / Region | Address Range | EMU-03 Status | Classification | Notes |
|---|---|---|---|---|
| SRAM / Vectors | `0x00000000–0x0000FFFF` | Modeled (64 KiB) | S | Holds `plat_vectors_install()`. |
| SDRAM | `0x80000000–0x81FFFFFF` | Modeled (32 MiB) | S | Flat boot0 handover region. |
| `SRAM_CTRL` | `0x01C00000–0x01C000FF` | Modeled | S | `CTRL0`/`CTRL1`; undocumented offsets fault. |
| CCU | `0x01C20000–0x01C203FF` | Modeled | S / SIMPLIFIED | Instant PLL lock bit 28. |
| INTC | `0x01C20400–0x01C207FF` | Stubbed | UNIMPLEMENTED | Strict fault (R25-R1 polls). |
| PIO (PA–PF) | `0x01C20800–0x01C20BFF` | Modeled + LCD/Panel | S / I | Bit-bang LCD + shift-chain keys. |
| Timer 1 & WDOG | `0x01C20C00–0x01C20FFF` | Modeled | S / SIMPLIFIED | Deterministic `-300` tick/read countdown. |
| PWM (CH0/CH1) | `0x01C21000–0x01C213FF` | Modeled | S / SIMPLIFIED | Ready bit clear. |
| LRADC | `0x01C23400–0x01C237FF` | Modeled | S / SIMPLIFIED | `DATA0 = 0`. |
| UART0 / 1 / 2 | `0x01C25000–0x01C25BFF` | Modeled | S / SIMPLIFIED | TX captured; `LSR = 0x60`. |
| SPI0 (NOR Flash) | `0x01C05000–0x01C05FFF` | Modeled + W25Q32JV | S / SIMPLIFIED | Blank `0xFF` or local file; `0x03`, `0x9F`, `0x90`, `0xAB`. |
| SPI1 (FPGA Link) | `0x01C06000–0x01C06FFF` | Modeled | S | Big-endian R/W + `0x8A` burst stream. |
| FPGA State Machine | via SPI1 | **Full EMU-03 acquisition** | S / R / I / SIMPLIFIED | `IDLE/ARMED/TRIGGERED/DONE`, real `REG_0x12` `(hi<<8)\|lo`, edge-crossing `TRIGPOS` (`0x09`), `STATUS` bits 0/1 (`0x0F`), 16 KiB coherent rings, `0x8A` burst readout. |
| Signal Lab (CH1/CH2) | `signals/sources.py` | **Implemented** | SIMPLIFIED | `dc`, `sine`, `square`, `triangle`, `sawtooth`, `pulse`, deterministic noise, clipping, CSV replay. |
| USB MUSB OTG | `0x01C13000–0x01C13FFF` | Modeled (disconnected) | S / SIMPLIFIED | Byte/halfword/word regs; `HSMODE=0`. |
| LCD Controller | via `PD0–PD10` | Modeled (320×240 RGB565) | S | Renders genuine firmware waveforms & measurements. |
| Front Panel Keys | `PD11/12/17/18/19`, `PE11` | Modeled (provisional IDs) | S | 24-bit shift chain + rows + modifier. |
| Board Profile V9.14 | `boards/v9_14_stub.py` | Placeholder | UNIMPLEMENTED | Rejected cleanly at startup. |
