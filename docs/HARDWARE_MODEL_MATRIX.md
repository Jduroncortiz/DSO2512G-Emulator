# Hardware-Model Coverage Matrix (EMU-01, V10.1.1-III)

Evidence tags:
- **S**: Documented from stock V2.0.5-III binary facts (`DSO2512G-Firmware`).
- **R**: Reconstructed driver behaviour verified offline.
- **I**: Inferred from call order / F1C100s user manual.
- **SIMPLIFIED**: Deliberate emulation simplification, explicitly flagged in runtime traces.
- **UNIMPLEMENTED**: Not modeled in EMU-01; access raises explicit fault in strict mode.

| Block / Region | Address Range | EMU-01 Status | Classification | Notes & Simplifications |
|---|---|---|---|---|
| SRAM / Exception Vectors | `0x00000000–0x0000FFFF` | Modeled (64 KiB RAM) | S | Holds installed ARM vectors (`plat_vectors_install`). |
| SDRAM | `0x80000000–0x81FFFFFF` | Modeled (32 MiB RAM) | S | Assumes boot0 handover; app body loaded at `0x80000000`. |
| CCU (Clocks & Resets) | `0x01C20000–0x01C203FF` | Modeled | S / SIMPLIFIED | Stores PLL/bus/gate/reset regs. **SIMPLIFIED**: PLL_CPU lock bit 28 asserted immediately when bit 31 enabled. |
| INTC (Interrupt Controller) | `0x01C20400–0x01C207FF` | Stubbed | UNIMPLEMENTED | Raises explicit `UNSUPPORTED` fault in strict mode (native R25-R1 masks IRQ/FIQ). |
| PIO / GPIO (PA–PF) | `0x01C20800–0x01C20BFF` | Modeled (register storage) | S / I | Port stride `0x24` (`PD=0x01C2086C`, `PE=0x01C20890`, `PF=0x01C208B4`). No external LCD/key wiring yet. |
| Timer 1 (`TMR1`) | `0x01C20C20–0x01C20C2F` | Modeled | S / SIMPLIFIED | **SIMPLIFIED**: Reload bit 1 self-clears; `CUR` decrements 300 ticks/read deterministically so bounded delays terminate. |
| Watchdog (`WDOG`) | `0x01C20CB0–0x01C20CBF` | Modeled (logging only) | S / SIMPLIFIED | Logs `0x14AF` feeds and mode/cfg writes; does not trigger reset in EMU-01. |
| PWM (CH0/CH1) | `0x01C21000–0x01C213FF` | Modeled | S / SIMPLIFIED | **SIMPLIFIED**: CH1 busy bit 29 reports clear (ready). |
| LRADC | `0x01C23400–0x01C237FF` | Modeled | S / SIMPLIFIED | Stores CTRL; `DATA0` returns 0 (no battery/key voltage connected, flagged). |
| UART2 (Console) | `0x01C25800–0x01C25BFF` | Modeled | S / SIMPLIFIED | Captures TX bytes to console/trace; **SIMPLIFIED**: `LSR` reports `0x60` (`THRE|TEMT`). |
| UART0 / UART1 | `0x01C25000–0x01C257FF` | Modeled | S / SIMPLIFIED | Same 16550 model as UART2. |
| SPI0 (NOR Flash) | `0x01C05000–0x01C05FFF` | Modeled (no flash slave) | S / SIMPLIFIED | Synchronous FIFO exchange; returns `0xFF` (no flash image attached). |
| SPI1 (FPGA Link) | `0x01C06000–0x01C06FFF` | Modeled + `V10FpgaModel` | S / SIMPLIFIED | Synchronous FIFO exchange wired to V10 big-endian FPGA model. |
| FPGA Register File (V10) | via SPI1 | Minimal stateful model | S / I / UNIMPLEMENTED | Stores written big-endian 32-bit regs (incl. `0x11` self-test); uninitialized reads flagged explicitly; no burst sample synthesis. |
| USB MUSB OTG | `0x01C13000–0x01C13FFF` | Stubbed | UNIMPLEMENTED | Raises explicit `UNSUPPORTED` fault in strict mode (planned EMU-02). |
| LCD Bit-Bang Display | via PD0–PD10 GPIO | Not decoded | UNIMPLEMENTED | Pin writes are logged in PIO; framebuffer decoding planned for EMU-02. |
| Virtual Signal Sources | `src/dso_emu/signals/` | Interface stub | UNIMPLEMENTED | Raises `NotImplementedError` (planned EMU-02). |
| Board Profile V9.14 | `boards/v9_14_stub.py` | Placeholder only | UNIMPLEMENTED | Rejected cleanly at startup; prevents V10 lock-in. |
