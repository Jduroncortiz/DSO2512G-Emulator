# SDK-01 Emulator Integration Contract (EMU-04-R1)

This contract documents the stable CLI/launch interface for `DSO2512G-SDK` so newly compiled firmware candidates (FW-DEV-02, FW-DEV-03, etc.) can be launched **without modifying emulator internals**.

## Launch Command

```powershell
# Windows (venv Python)
C:\GitHub\DSO2512G-Emulator\.venv\Scripts\python.exe -m dso_emu <firmware.bin|.elf> [options]

# Linux
.venv/bin/python -m dso_emu <firmware.bin|.elf> [options]
```

## CLI Arguments

| Flag | Default | Description |
|---|---|---|
| `<firmware>` | required (unless `--gui`) | Path to local ARM `.bin` (raw flat @ `0x80000000`) or `.elf` (`PT_LOAD`, entry `e_entry`). |
| `--gui` | off | Launch desktop Instrument View + Debugger + USB Console. |
| `--board` | `v10.1.1-iii` | Board profile (`v10.1.1-iii` active; `v9.14` placeholder). |
| `--base <addr>` | `0x80000000` | Load base address for raw `.bin`. |
| `--entry <addr>` | `e_entry` / base | Override entry point PC. |
| `--sha256 <hex>` | none | Enforce full 64-hex SHA-256 verification before booting; exits non-zero on mismatch. |
| `--nor-flash <path>` | blank `0xFF` | Optional local 4 MiB SPI0 W25Q32JV flash image (never redistributed). |
| `--signal {sine,dc}` | `sine` | Initial virtual CH1/CH2 signal source. |
| `--max-insns <N>` | `200000` | Bounded ARM instruction limit. |
| `--trace-level {full,uart-only,off}` | `full` | MMIO tracing verbosity (`uart-only` recommended for 10M+ instruction runs). |
| `--breakpoint <addr>` | none | Stop execution at address (repeatable). |
| `--permissive-mmio` | off | Log unmapped/unsupported MMIO instead of halting immediately. |
| `--screenshot <path.ppm>` | none | Save firmware-generated 320×240 RGB565 LCD framebuffer as PPM (P6). |
| `--trace-json <path>` | none | Export reproducible JSON execution trace. |
| `--trace-txt <path>` | none | Export human-readable execution trace. |
| `--disasm` | off | Record bounded instruction tail disassembly. |

## Loopback TCP USB Bridge (Software Transport — Not OS USB Enumeration)

- Bound strictly to `127.0.0.1` (default port `15120`, configurable).
- Protocol: ASCII lines terminated by `\n` (trailing `\r` accepted).
- Every request passes verbatim through `VirtualUsbHost` → `UsbMusbPeripheral` (`0x01C13000`) → actual ARM firmware.
- Concurrent clients are serialized via a mutex to protect endpoint FIFOs.
- Example external client: `examples/usb_client_demo.py --host 127.0.0.1 --port 15120`.

## Exit Status & Artifacts

- Exit `0`: completed bounded run (or GUI closed cleanly).
- Non-zero: missing firmware, SHA-256 mismatch, invalid arguments, or unimplemented board profile.
- Local traces, screenshots, and bundles live in `traces/` (gitignored).
