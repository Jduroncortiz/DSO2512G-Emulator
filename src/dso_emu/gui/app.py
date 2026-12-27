"""Minimal cross-platform desktop debugger interface (Tkinter stdlib — zero extra GUI deps).

Displays:
- Loaded firmware identity (filename, format, SHA-256, entry)
- Execution status (state, stop reason, instruction count)
- CPU registers (R0-R12, SP, LR, PC, CPSR)
- Memory inspection (hex/ASCII dump)
- Peripheral access log & UART2 console output
- Run, Pause, Reset, Single-Step, Load, and Export Trace controls
"""

from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from dso_emu.machine import EmulatorMachine


def _format_hexdump(base: int, data: bytes) -> str:
    lines: list[str] = []
    for off in range(0, len(data), 16):
        chunk = data[off : off + 16]
        hex_part = " ".join(f"{b:02X}" for b in chunk)
        ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"{base + off:08X}  {hex_part:<47s}  |{ascii_part}|")
    return "\n".join(lines)


class DebuggerApp(tk.Tk):
    """Minimal EMU-01 debugger window."""

    def __init__(self, *, initial_firmware: str | None = None, board_name: str = "v10.1.1-iii") -> None:
        super().__init__()
        self.title("DSO2512G-Emulator (EMU-01 Debugger)")
        self.geometry("1120x740")
        self.minsize(920, 620)

        self.machine = EmulatorMachine(board_name=board_name, strict_mmio=True)
        self._running = False
        self._worker: threading.Thread | None = None

        self._build_ui()
        if initial_firmware:
            self._load_path(initial_firmware)
        self._refresh_all()

    def _build_ui(self) -> None:
        # Top control toolbar
        bar = ttk.Frame(self, padding=6)
        bar.pack(fill=tk.X)

        ttk.Button(bar, text="Load Firmware...", command=self._on_load).pack(side=tk.LEFT, padx=2)
        self.btn_run = ttk.Button(bar, text="Run", command=self._on_run)
        self.btn_run.pack(side=tk.LEFT, padx=2)
        self.btn_pause = ttk.Button(bar, text="Pause", command=self._on_pause, state=tk.DISABLED)
        self.btn_pause.pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Step", command=self._on_step).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Reset", command=self._on_reset).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Export Trace...", command=self._on_export).pack(side=tk.LEFT, padx=8)

        ttk.Label(bar, text="Max insns:").pack(side=tk.LEFT, padx=(12, 2))
        self.var_max_insns = tk.StringVar(value="100000")
        ttk.Entry(bar, textvariable=self.var_max_insns, width=10).pack(side=tk.LEFT)

        self.var_strict = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            bar, text="Strict MMIO", variable=self.var_strict, command=self._on_toggle_strict
        ).pack(side=tk.LEFT, padx=10)

        # Firmware & execution status banner
        info = ttk.LabelFrame(self, text="Firmware Identity & Execution Status", padding=6)
        info.pack(fill=tk.X, padx=6, pady=(0, 6))

        self.var_fw = tk.StringVar(value="No firmware loaded")
        self.var_sha = tk.StringVar(value="-")
        self.var_status = tk.StringVar(value="IDLE | Instructions: 0 | PC: -")

        ttk.Label(info, text="Firmware:").grid(row=0, column=0, sticky=tk.W)
        ttk.Label(info, textvariable=self.var_fw).grid(row=0, column=1, sticky=tk.W, padx=6)
        ttk.Label(info, text="SHA-256:").grid(row=1, column=0, sticky=tk.W)
        ttk.Label(info, textvariable=self.var_sha, font=("TkFixedFont", 9)).grid(
            row=1, column=1, sticky=tk.W, padx=6
        )
        ttk.Label(info, text="Status:").grid(row=2, column=0, sticky=tk.W)
        ttk.Label(info, textvariable=self.var_status, font=("TkFixedFont", 9)).grid(
            row=2, column=1, sticky=tk.W, padx=6
        )

        # Main split pane
        paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=6, pady=(0, 6))

        # Left column: CPU Registers
        reg_frame = ttk.LabelFrame(paned, text="CPU Registers (ARM926EJ-S)", padding=6)
        paned.add(reg_frame, weight=1)
        self.reg_text = tk.Text(reg_frame, width=24, font=("TkFixedFont", 10), state=tk.DISABLED)
        self.reg_text.pack(fill=tk.BOTH, expand=True)

        # Right column: Notebook (MMIO log, UART output, Memory inspector)
        right = ttk.Notebook(paned)
        paned.add(right, weight=4)

        # Tab 1: Peripheral Access Log
        mmio_tab = ttk.Frame(right, padding=4)
        right.add(mmio_tab, text="Peripheral Access Log")
        self.mmio_text = scrolledtext.ScrolledText(mmio_tab, font=("TkFixedFont", 9), state=tk.DISABLED)
        self.mmio_text.pack(fill=tk.BOTH, expand=True)

        # Tab 2: UART Console
        uart_tab = ttk.Frame(right, padding=4)
        right.add(uart_tab, text="UART Output")
        self.uart_text = scrolledtext.ScrolledText(uart_tab, font=("TkFixedFont", 10), state=tk.DISABLED)
        self.uart_text.pack(fill=tk.BOTH, expand=True)

        # Tab 3: Memory Inspector
        mem_tab = ttk.Frame(right, padding=4)
        right.add(mem_tab, text="Memory Inspector")
        mem_bar = ttk.Frame(mem_tab)
        mem_bar.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(mem_bar, text="Address:").pack(side=tk.LEFT)
        self.var_mem_addr = tk.StringVar(value="0x80000000")
        ttk.Entry(mem_bar, textvariable=self.var_mem_addr, width=14).pack(side=tk.LEFT, padx=4)
        ttk.Label(mem_bar, text="Length:").pack(side=tk.LEFT)
        self.var_mem_len = tk.StringVar(value="256")
        ttk.Entry(mem_bar, textvariable=self.var_mem_len, width=8).pack(side=tk.LEFT, padx=4)
        ttk.Button(mem_bar, text="Inspect", command=self._refresh_memory).pack(side=tk.LEFT, padx=4)
        self.mem_text = scrolledtext.ScrolledText(mem_tab, font=("TkFixedFont", 9), state=tk.DISABLED)
        self.mem_text.pack(fill=tk.BOTH, expand=True)

    def _on_toggle_strict(self) -> None:
        self.machine.bus.strict_mmio = self.var_strict.get()

    def _on_load(self) -> None:
        path = filedialog.askopenfilename(
            title="Select DSO2512G ARM firmware binary or ELF",
            filetypes=[("Firmware images", "*.bin *.elf"), ("All files", "*.*")],
        )
        if path:
            self._load_path(path)

    def _load_path(self, path: str) -> None:
        try:
            img = self.machine.load(path)
        except Exception as exc:
            messagebox.showerror("Load Error", str(exc))
            return
        self.var_fw.set(
            f"{img.filename} | {img.format} | {img.size_bytes} B | "
            f"entry 0x{img.entry_point:08X} | board {self.machine.board.name}"
        )
        self.var_sha.set(img.sha256)
        self._refresh_all()

    def _on_run(self) -> None:
        if self.machine.firmware is None:
            messagebox.showinfo("No Firmware", "Load a local firmware binary or ELF first.")
            return
        if self._running:
            return
        try:
            max_insns = int(self.var_max_insns.get(), 0)
        except ValueError:
            messagebox.showerror("Invalid Limit", "Max instructions must be an integer.")
            return

        self._running = True
        self.btn_run.config(state=tk.DISABLED)
        self.btn_pause.config(state=tk.NORMAL)
        self.var_status.set("RUNNING...")

        def _worker() -> None:
            self.machine.run(max_instructions=max_insns, record_disasm=True)
            self.after(0, self._on_run_finished)

        self._worker = threading.Thread(target=_worker, daemon=True)
        self._worker.start()

    def _on_run_finished(self) -> None:
        self._running = False
        self.btn_run.config(state=tk.NORMAL)
        self.btn_pause.config(state=tk.DISABLED)
        self._refresh_all()

    def _on_pause(self) -> None:
        if self._running:
            self.machine.cpu.request_stop()

    def _on_step(self) -> None:
        if self.machine.firmware is None:
            messagebox.showinfo("No Firmware", "Load a local firmware binary or ELF first.")
            return
        if self._running:
            return
        self.machine.step()
        self._refresh_all()

    def _on_reset(self) -> None:
        if self._running:
            self.machine.cpu.request_stop()
        self.machine.reset()
        self._refresh_all()

    def _on_export(self) -> None:
        if self.machine.firmware is None:
            messagebox.showinfo("No Firmware", "Nothing to export — load firmware first.")
            return
        path = filedialog.asksaveasfilename(
            title="Export Execution Trace",
            defaultextension=".json",
            filetypes=[("JSON Trace", "*.json"), ("Text Trace", "*.txt")],
        )
        if not path:
            return
        trace = self.machine.build_trace()
        p = Path(path)
        if p.suffix.lower() == ".txt":
            self.machine.tracer.export_text(p, trace)
        else:
            self.machine.tracer.export_json(p, trace)
        messagebox.showinfo("Trace Exported", f"Saved trace to:\n{p}")

    def _set_text(self, widget: tk.Text, content: str) -> None:
        widget.config(state=tk.NORMAL)
        widget.delete("1.0", tk.END)
        widget.insert(tk.END, content)
        widget.config(state=tk.DISABLED)

    def _refresh_all(self) -> None:
        # Status
        res = self.machine.last_result
        if self.machine.firmware is None:
            self.var_status.set("IDLE (no firmware loaded)")
        elif res is None:
            self.var_status.set(
                f"READY | Insns: {self.machine.cpu.total_instructions} | "
                f"PC: 0x{self.machine.firmware.entry_point:08X} | Engine: {self.machine.cpu.engine_name}"
            )
        else:
            detail = f" | {res.error}" if res.error else ""
            self.var_status.set(
                f"{res.stop_reason} | Insns: {self.machine.cpu.total_instructions} | "
                f"PC: 0x{res.stop_pc:08X}{detail}"
            )

        # Registers
        regs = self.machine.registers()
        reg_lines = [f"{name:<5s}: 0x{val:08X}" for name, val in regs.items()]
        self._set_text(self.reg_text, "\n".join(reg_lines))

        # MMIO log (show last 400 lines for UI responsiveness)
        events = self.machine.tracer.mmio_events[-400:]
        mmio_str = "\n".join(e.format_line() for e in events) if events else "(no MMIO accesses yet)"
        self._set_text(self.mmio_text, mmio_str)

        # UART output
        uart = self.machine.tracer.uart_output
        self._set_text(self.uart_text, uart if uart else "(no UART output yet)")

        self._refresh_memory()

    def _refresh_memory(self) -> None:
        if self.machine.firmware is None:
            self._set_text(self.mem_text, "(load firmware to inspect memory)")
            return
        try:
            addr = int(self.var_mem_addr.get(), 0)
            length = max(16, min(4096, int(self.var_mem_len.get(), 0)))
            data = self.machine.read_memory(addr, length)
            self._set_text(self.mem_text, _format_hexdump(addr, data))
        except Exception as exc:
            self._set_text(self.mem_text, f"Cannot read memory: {exc}")


def launch_gui(*, initial_firmware: str | None = None, board_name: str = "v10.1.1-iii") -> None:
    app = DebuggerApp(initial_firmware=initial_firmware, board_name=board_name)
    app.mainloop()
