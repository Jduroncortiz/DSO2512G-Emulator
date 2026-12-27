# Engine Selection and Feasibility Report (EMU-01)

## Target Platform

- **SoC**: Allwinner F1C100s
- **Core**: ARM926EJ-S (ARMv5TE, little-endian; ARM state in stock V2.0.5-III and native R25-R1)
- **Active Board Profile**: PCB V10.1.1-III (32 MiB SDRAM at `0x80000000`, boot0 handover in SVC mode)
- **Future Board Profile**: PCB V9.14/V9.15 (architectural placeholder preserved)

## Comparative Evaluation

| Criterion | Unicorn Engine 2.1.1 | QEMU (`qemu-system-arm`) | Renode |
|---|---|---|---|
| ARM / Thumb instruction support | Full ARMv5TE / ARM & Thumb via QEMU TCG core | Full ARM926EJ-S TCG emulation | Full ARM via tlib (QEMU-derived) |
| Processor modes & exceptions | Mode switch (`msr cpsr_c`) works; bare-metal exception vector dispatch requires explicit host handling | Full hardware banked modes and exception vectoring | Full banked modes and exception dispatch |
| MMU & CP15 behaviour | Partial CP15 register emulation (`SCTLR`, etc.); **no full hardware MMU page-table walk** in standard Unicorn | Complete CP15, MMU, TLB, I/D-cache state | Complete CP15 / MMU in tlib |
| Memory-mapped peripheral hooks | Native `uc.mmio_map` Python callbacks with exact read/write interception & zero-race tracing | Requires C machine/device models or custom plugin | C# peripheral models + scriptable REPL |
| Interrupt handling | Software-injected / hook-driven (`UC_HOOK_INTR`) | Full IRQ/FIQ lines + GIC/INTC modeling | First-class virtual IRQ lines |
| Deterministic execution | Exact instruction-count bound (`count=N`), deterministic Python callbacks | Good with `-icount`, harder to step single instruction from Python | Good virtual-time determinism |
| Debugging & tracing | Direct Python inspection, `UC_HOOK_CODE`, Capstone disassembly, JSON/text traces | GDB stub (`-s -S`), `-d` trace logs | GDB stub + Monitor + Analyzer |
| Windows & Linux compatibility | `pip install unicorn` prebuilt wheels on both OSes | Separate installer / MSYS2 / build on Windows | Separate .NET/Mono runtime & package |
| Licensing & distribution | **GPL-2.0** (PyPI dependency; emulator code itself is MIT) | **GPL-2.0** | **MIT** (with GPL/LGPL components in tlib) |
| Existing project proof | **Proven in `DSO2512G-Firmware`** (20+ `emu_diff_*.py` differential scripts) | No F1C100s machine in mainline QEMU | No F1C100s platform in mainline Renode |

## Decision

**Selected engine for EMU-01: Unicorn Engine (`unicorn==2.1.1`)** behind an abstract `CpuEngine` interface (`src/dso_emu/cpu/base.py`).

### Justification

1. **Immediate cross-platform reproducibility**: Installs via a single `pip install -r requirements.txt` command on both Windows and Linux with no external compiler or runtime assembly.
2. **Demonstrated feasibility on actual DSO2512G firmware**: Already used successfully in `DSO2512G-Firmware` to execute real ARM926EJ-S stock and native routines.
3. **Superior MMIO observability**: `uc.mmio_map` intercepts every single peripheral read/write deterministically in Python, enabling explicit `S` / `R` / `I` / `SIMPLIFIED` / `UNIMPLEMENTED` provenance logging without modifying firmware.
4. **No lock-in**: The `CpuEngine` abstraction isolates Unicorn so that QEMU or Renode can be added as an alternate backend in EMU-02/EMU-03 if full hardware MMU page-table walking or interrupt-driven MUSB/timer execution becomes necessary.

### Known Limitations Accepted for EMU-01

- Unicorn does not perform full hardware ARM926EJ-S MMU translation or cache maintenance when `plat_mmu_enable` writes CP15.
- Bare-metal IRQ/FIQ lines are not modeled in EMU-01 (acceptable for native R25-R1, which masks IRQ/FIQ and polls peripherals).
- Exact CP15 behaviour on the actual R25-R1 binary is recorded empirically in `docs/EMU01_EXECUTION_REPORT.md`.
