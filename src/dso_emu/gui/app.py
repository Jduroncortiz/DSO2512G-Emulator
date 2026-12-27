"""Interactive desktop instrument & debugger frontend (EMU-02, Tkinter stdlib).

Features:
- Instrument View displaying the ACTUAL firmware-generated 320x240 LCD framebuffer
- Pixel-perfect 1x, 2x, and 3x integer scaling
- Provisional virtual physical buttons (`K02..K17`, `PE11` power/mod) wired to real GPIO
- Short-press and long-press actions, keyboard mappings, virtual signal source selector
- Screenshot export (.ppm or .png via stdlib zlib/struct)
- Full access to existing Debugger views (CPU registers, MMIO log, UART, Memory inspector)
"""

from __future__ import annotations

import struct
import threading
import tkinter as tk
import zlib
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from dso_emu.machine import EmulatorMachine
from dso_emu.profiles import FirmwareProfile, load_local_profiles
from dso_emu.signals.sources import WAVEFORMS, ChannelConfig, DcSignalSource, DualChannelSignalLab, SineSignalSource

# Confirmed front-panel key labels (verified via real virtual GPIO on factory V2.0.5-III)
CONFIRMED_KEY_LABELS: dict[int, str] = {
    2: "K02 MENU",
    3: "K03 STOP*",
    5: "K05 CH1/CH2",
    8: "K08 GEN",
    9: "K09 EXIT/OK",
    11: "K11 AUTO",
    15: "K15 RUN/STOP",
}


def _format_hexdump(base: int, data: bytes) -> str:
    lines: list[str] = []
    for off in range(0, len(data), 16):
        chunk = data[off : off + 16]
        hex_part = " ".join(f"{b:02X}" for b in chunk)
        ascii_part = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"{base + off:08X}  {hex_part:<47s}  |{ascii_part}|")
    return "\n".join(lines)


def _save_png_from_rgb(path: Path, width: int, height: int, rgb: bytes) -> None:
    raw = b"".join(b"\x00" + rgb[y * width * 3 : (y + 1) * width * 3] for y in range(height))

    def _chunk(tag: bytes, body: bytes) -> bytes:
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

    png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(raw, 9))
        + _chunk(b"IEND", b"")
    )
    path.write_bytes(png)


class DebuggerApp(tk.Tk):
    """EMU-02 interactive DSO2512G instrument & debugger window."""

    def __init__(
        self,
        *,
        initial_firmware: str | None = None,
        board_name: str = "v10.1.1-iii",
        nor_flash_path: str | None = None,
        strict_mmio: bool = True,
        trace_level: str = "uart-only",
        signal: str = "sine",
        expected_sha256: str | None = None,
    ) -> None:
        super().__init__()
        self.title("DSO2512G-Emulator (EMU-02 — EMULATION ONLY, NOT HARDWARE)")
        self.geometry("1220x820")
        self.minsize(980, 680)

        sig = DcSignalSource(160, 96) if signal == "dc" else SineSignalSource()
        self.machine = EmulatorMachine(
            board_name=board_name,
            strict_mmio=strict_mmio,
            trace_level=trace_level,
            nor_flash_path=nor_flash_path,
            signal_source=sig,
        )
        self._init_trace_level = trace_level
        self._init_signal = signal
        self._profiles: list[FirmwareProfile] = load_local_profiles()
        self._running = False
        self._worker: threading.Thread | None = None
        self._lcd_photo: tk.PhotoImage | None = None
        self._scale = tk.IntVar(value=2)
        self._long_press = tk.BooleanVar(value=False)

        self._build_ui()
        self._bind_keys()
        if initial_firmware:
            self._load_path(initial_firmware, expected_sha256=expected_sha256)
        self._refresh_all()
        self.after(200, self._periodic_lcd_refresh)

    def _build_ui(self) -> None:
        # Optional local firmware profile bar (loaded from gitignored local/profiles.json)
        if self._profiles:
            prof_bar = ttk.Frame(self, padding=(6, 4, 6, 0))
            prof_bar.pack(fill=tk.X)
            ttk.Label(prof_bar, text="Profile:").pack(side=tk.LEFT, padx=(0, 4))
            self.var_profile = tk.StringVar(value=self._profiles[0].name)
            prof_cb = ttk.Combobox(
                prof_bar,
                textvariable=self.var_profile,
                values=[p.name for p in self._profiles],
                width=34,
                state="readonly",
            )
            prof_cb.pack(side=tk.LEFT, padx=2)
            ttk.Button(prof_bar, text="Load Profile", command=self._on_load_profile).pack(side=tk.LEFT, padx=4)
            ttk.Label(prof_bar, text="(from gitignored local/profiles.json)", font=("TkFixedFont", 8)).pack(
                side=tk.LEFT, padx=4
            )

        # Top control toolbar
        bar = ttk.Frame(self, padding=6)
        bar.pack(fill=tk.X)

        ttk.Button(bar, text="Load Firmware...", command=self._on_load).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Load NOR...", command=self._on_load_nor).pack(side=tk.LEFT, padx=2)
        self.btn_run = ttk.Button(bar, text="Run", command=self._on_run)
        self.btn_run.pack(side=tk.LEFT, padx=2)
        self.btn_pause = ttk.Button(bar, text="Pause", command=self._on_pause, state=tk.DISABLED)
        self.btn_pause.pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Step", command=self._on_step).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Reset", command=self._on_reset).pack(side=tk.LEFT, padx=2)
        ttk.Button(bar, text="Screenshot...", command=self._on_screenshot).pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="Export Trace...", command=self._on_export).pack(side=tk.LEFT, padx=2)

        ttk.Label(bar, text="Insns:").pack(side=tk.LEFT, padx=(8, 2))
        self.var_max_insns = tk.StringVar(value="15000000")
        ttk.Entry(bar, textvariable=self.var_max_insns, width=10).pack(side=tk.LEFT)

        self.var_continuous = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Continuous", variable=self.var_continuous).pack(side=tk.LEFT, padx=6)

        ttk.Label(bar, text="Trace:").pack(side=tk.LEFT, padx=(8, 2))
        self.var_trace = tk.StringVar(value=self._init_trace_level)
        trace_cb = ttk.Combobox(
            bar, textvariable=self.var_trace, values=("uart-only", "full", "off"), width=9, state="readonly"
        )
        trace_cb.pack(side=tk.LEFT)
        trace_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_trace_change())

        ttk.Label(bar, text="Signal:").pack(side=tk.LEFT, padx=(8, 2))
        self.var_signal = tk.StringVar(value=self._init_signal)
        sig_cb = ttk.Combobox(
            bar, textvariable=self.var_signal, values=("sine", "dc"), width=6, state="readonly"
        )
        sig_cb.pack(side=tk.LEFT)
        sig_cb.bind("<<ComboboxSelected>>", lambda _e: self.machine.set_signal_source(self.var_signal.get()))

        # Status banner
        info = ttk.LabelFrame(self, text="Emulation Status (Software Emulation — Not Physically Validated)", padding=5)
        info.pack(fill=tk.X, padx=6, pady=(0, 6))
        self.var_fw = tk.StringVar(value="No firmware loaded")
        self.var_status = tk.StringVar(value="IDLE | Insns: 0 | PC: -")
        ttk.Label(info, textvariable=self.var_fw).pack(anchor=tk.W)
        ttk.Label(info, textvariable=self.var_status, font=("TkFixedFont", 9)).pack(anchor=tk.W)

        # Top-level tabs: Instrument View vs Debugger View
        top_nb = ttk.Notebook(self)
        top_nb.pack(fill=tk.BOTH, expand=True, padx=6, pady=(0, 6))

        # --- Tab 1: Instrument View ---
        inst = ttk.Frame(top_nb, padding=8)
        top_nb.add(inst, text="Instrument View (Native Firmware LCD)")

        left_col = ttk.Frame(inst)
        left_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scale_bar = ttk.Frame(left_col)
        scale_bar.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(scale_bar, text="LCD Scale:").pack(side=tk.LEFT)
        for s in (1, 2, 3):
            ttk.Radiobutton(
                scale_bar, text=f"{s}x", variable=self._scale, value=s, command=self._render_lcd
            ).pack(side=tk.LEFT, padx=4)
        self.var_lcd_stats = tk.StringVar(value="LCD: 320x240 RGB565 (waiting for firmware)")
        ttk.Label(scale_bar, textvariable=self.var_lcd_stats, font=("TkFixedFont", 9)).pack(side=tk.RIGHT)

        self.lcd_label = ttk.Label(left_col, relief=tk.SUNKEN, anchor=tk.CENTER)
        self.lcd_label.pack(pady=6)

        # Live Virtual Input Signal Generator (CH1 & CH2 independent, hot-swap safe during Continuous run)
        sig_lab = ttk.LabelFrame(
            left_col,
            text="Virtual Input Signal Generator (8-bit ADC codes [0..255], 128=center — NOT calibrated volts)",
            padding=6,
        )
        sig_lab.pack(fill=tk.X, pady=(4, 0))
        self._ch_vars: dict[int, dict[str, tk.Variable]] = {}
        defaults = {
            0: (True, "sine", "4.0", "128.0", "128.0", "0.0"),
            1: (True, "square", "2.0", "96.0", "128.0", "0.0"),
        }
        for row_idx, ch in enumerate((0, 1)):
            en_def, wf_def, fr_def, amp_def, off_def, ph_def = defaults[ch]
            v_en = tk.BooleanVar(value=en_def)
            v_wf = tk.StringVar(value=wf_def)
            v_fr = tk.StringVar(value=fr_def)
            v_amp = tk.StringVar(value=amp_def)
            v_off = tk.StringVar(value=off_def)
            v_ph = tk.StringVar(value=ph_def)
            self._ch_vars[ch] = {"en": v_en, "wf": v_wf, "freq": v_fr, "amp": v_amp, "off": v_off, "phase": v_ph}

            ttk.Checkbutton(sig_lab, text=f"CH{ch+1}", variable=v_en).grid(row=row_idx, column=0, padx=3, sticky=tk.W)
            ttk.Combobox(sig_lab, textvariable=v_wf, values=WAVEFORMS, width=9, state="readonly").grid(
                row=row_idx, column=1, padx=2
            )
            ttk.Label(sig_lab, text="Cyc/1k:").grid(row=row_idx, column=2, padx=(6, 1))
            ttk.Entry(sig_lab, textvariable=v_fr, width=5).grid(row=row_idx, column=3, padx=1)
            ttk.Label(sig_lab, text="Vpp:").grid(row=row_idx, column=4, padx=(6, 1))
            ttk.Entry(sig_lab, textvariable=v_amp, width=5).grid(row=row_idx, column=5, padx=1)
            ttk.Label(sig_lab, text="Off:").grid(row=row_idx, column=6, padx=(6, 1))
            ttk.Entry(sig_lab, textvariable=v_off, width=5).grid(row=row_idx, column=7, padx=1)
            ttk.Label(sig_lab, text="Phase°:").grid(row=row_idx, column=8, padx=(6, 1))
            ttk.Entry(sig_lab, textvariable=v_ph, width=5).grid(row=row_idx, column=9, padx=1)

        ttk.Button(sig_lab, text="Apply Live", command=self._on_apply_signal_lab).grid(
            row=0, column=10, rowspan=2, padx=(10, 2), sticky=tk.NS
        )

        # Right column: Virtual Front-Panel Controls (confirmed + provisional)
        ctl_frame = ttk.LabelFrame(inst, text="Virtual Front Panel (GPIO)", padding=8)
        ctl_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=(10, 0))

        ttk.Checkbutton(
            ctl_frame, text="Long Press Mode (~800ms hold)", variable=self._long_press
        ).grid(row=0, column=0, columnspan=2, sticky=tk.W, pady=(0, 6))

        grid_btns = ttk.Frame(ctl_frame)
        grid_btns.grid(row=1, column=0, columnspan=2, sticky=tk.NSEW)
        for i, code in enumerate(range(2, 18)):
            r, c = divmod(i, 2)
            label = CONFIRMED_KEY_LABELS.get(code, f"K{code:02d} (prov)")
            btn = ttk.Button(
                grid_btns,
                text=label,
                width=13,
                command=lambda k=code: self._pulse_key(k),
            )
            btn.grid(row=r, column=c, padx=3, pady=2)

        ttk.Separator(ctl_frame, orient=tk.HORIZONTAL).grid(row=2, column=0, columnspan=2, sticky=tk.EW, pady=8)
        ttk.Button(
            ctl_frame, text="PE11 (PWR/Mod)", width=22, command=self._pulse_pe11
        ).grid(row=3, column=0, columnspan=2, pady=2)
        ttk.Button(
            ctl_frame, text="Virtual Reset", width=22, command=self._on_reset
        ).grid(row=4, column=0, columnspan=2, pady=2)

        ttk.Label(
            ctl_frame,
            text="Keys enter real PD11/PD12\nshift-chain & PE11 GPIO.\nPhysical labels provisional.",
            justify=tk.LEFT,
            font=("TkFixedFont", 8),
        ).grid(row=5, column=0, columnspan=2, pady=(10, 0), sticky=tk.W)

        # --- Tab 2: Debugger View ---
        dbg = ttk.PanedWindow(top_nb, orient=tk.HORIZONTAL)
        top_nb.add(dbg, text="Debugger (Registers / MMIO / UART / Memory)")

        reg_frame = ttk.LabelFrame(dbg, text="CPU Registers (ARM926EJ-S)", padding=6)
        dbg.add(reg_frame, weight=1)
        self.reg_text = tk.Text(reg_frame, width=24, font=("TkFixedFont", 10), state=tk.DISABLED)
        self.reg_text.pack(fill=tk.BOTH, expand=True)

        right_nb = ttk.Notebook(dbg)
        dbg.add(right_nb, weight=4)

        uart_tab = ttk.Frame(right_nb, padding=4)
        right_nb.add(uart_tab, text="UART Output")
        self.uart_text = scrolledtext.ScrolledText(uart_tab, font=("TkFixedFont", 10), state=tk.DISABLED)
        self.uart_text.pack(fill=tk.BOTH, expand=True)

        mmio_tab = ttk.Frame(right_nb, padding=4)
        right_nb.add(mmio_tab, text="Peripheral Access Log")
        self.mmio_text = scrolledtext.ScrolledText(mmio_tab, font=("TkFixedFont", 9), state=tk.DISABLED)
        self.mmio_text.pack(fill=tk.BOTH, expand=True)

        mem_tab = ttk.Frame(right_nb, padding=4)
        right_nb.add(mem_tab, text="Memory Inspector")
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

    def _bind_keys(self) -> None:
        self.bind("<space>", lambda _e: self._on_pause() if self._running else self._on_run())
        self.bind("r", lambda _e: self._on_reset())
        self.bind("p", lambda _e: self._pulse_pe11())
        for digit in range(1, 10):
            self.bind(str(digit), lambda _e, k=digit + 1: self._pulse_key(k))

    def _pulse_key(self, code: int) -> None:
        hold_ms = 800 if self._long_press.get() else 120
        self.machine.panel.set_key(code, True)
        self.after(hold_ms, lambda: self.machine.panel.set_key(code, False))

    def _pulse_pe11(self) -> None:
        hold_ms = 800 if self._long_press.get() else 120
        self.machine.panel.set_pe11(True)
        self.after(hold_ms, lambda: self.machine.panel.set_pe11(False))

    def _on_trace_change(self) -> None:
        self.machine.tracer.trace_level = self.var_trace.get()

    def _on_apply_signal_lab(self) -> None:
        """Hot-swap CH1/CH2 DualChannelSignalLab without restarting the emulator."""
        try:
            cfgs = []
            for ch in (0, 1):
                v = self._ch_vars[ch]
                cfgs.append(
                    ChannelConfig(
                        waveform=str(v["wf"].get()),
                        cycles_per_1000=float(v["freq"].get()),
                        vpp_codes=float(v["amp"].get()),
                        offset_codes=float(v["off"].get()),
                        phase_deg=float(v["phase"].get()),
                        enabled=bool(v["en"].get()),
                    )
                )
        except ValueError as exc:
            messagebox.showerror("Invalid Signal Parameter", str(exc))
            return
        lab = DualChannelSignalLab(ch1=cfgs[0], ch2=cfgs[1])
        self.machine.signal_source = lab
        self.machine.fpga.signal_source = lab

    def _on_load_profile(self) -> None:
        name = self.var_profile.get()
        match = next((p for p in self._profiles if p.name == name), None)
        if match is None:
            return
        if self._running:
            self._on_pause()
        try:
            if match.nor_flash_path:
                self.machine.nor_flash.load_file(match.nor_flash_path)
            else:
                self.machine.nor_flash.reset()
            self.machine.bus.strict_mmio = not match.permissive_mmio
            self.machine.tracer.trace_level = match.trace_level
            self.var_trace.set(match.trace_level)
            self.machine.set_signal_source(match.signal)
            self.var_signal.set(match.signal)
        except Exception as exc:
            messagebox.showerror("Profile Load Error", str(exc))
            return
        self._load_path(match.firmware_path, expected_sha256=match.expected_sha256)

    def _on_load(self) -> None:
        path = filedialog.askopenfilename(
            title="Select DSO2512G ARM firmware binary or ELF",
            filetypes=[("Firmware images", "*.bin *.elf"), ("All files", "*.*")],
        )
        if path:
            self._load_path(path)

    def _on_load_nor(self) -> None:
        path = filedialog.askopenfilename(
            title="Select local 4 MiB SPI0 NOR flash image",
            filetypes=[("NOR images", "*.bin *.img"), ("All files", "*.*")],
        )
        if path:
            try:
                self.machine.nor_flash.load_file(path)
                messagebox.showinfo("NOR Flash Loaded", f"Attached: {self.machine.nor_flash.source}")
            except Exception as exc:
                messagebox.showerror("NOR Load Error", str(exc))

    def _load_path(self, path: str, *, expected_sha256: str | None = None) -> None:
        try:
            img = self.machine.load(path, expected_sha256=expected_sha256)
        except Exception as exc:
            messagebox.showerror("Load Error", str(exc))
            return
        mmio_mode = "STRICT" if self.machine.bus.strict_mmio else "PERMISSIVE"
        self.var_fw.set(
            f"{img.filename} ({img.format}, {img.size_bytes} B) | "
            f"SHA-256: {img.sha256[:16]}... | NOR: {self.machine.nor_flash.source} | MMIO: {mmio_mode}"
        )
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

        continuous = bool(self.var_continuous.get())
        self._running = True
        self.btn_run.config(state=tk.DISABLED)
        self.btn_pause.config(state=tk.NORMAL)
        self.var_status.set("RUNNING (emulation active)...")

        def _worker() -> None:
            if continuous:
                chunk = 2_000_000
                while self._running:
                    res = self.machine.run(max_instructions=chunk, record_disasm=False)
                    if res.stop_reason != "STEP_LIMIT":
                        break
            else:
                self.machine.run(max_instructions=max_insns, record_disasm=False)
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
            self._running = False
            self.machine.cpu.request_stop()

    def _on_step(self) -> None:
        if self.machine.firmware is None or self._running:
            return
        self.machine.step()
        self._refresh_all()

    def _on_reset(self) -> None:
        if self._running:
            self.machine.cpu.request_stop()
        self.machine.reset()
        self._refresh_all()

    def _on_screenshot(self) -> None:
        path = filedialog.asksaveasfilename(
            title="Save Firmware-Generated LCD Screenshot",
            defaultextension=".png",
            filetypes=[("PNG image", "*.png"), ("PPM image", "*.ppm")],
        )
        if not path:
            return
        p = Path(path)
        if p.suffix.lower() == ".ppm":
            self.machine.lcd.export_ppm(p)
        else:
            _save_png_from_rgb(p, self.machine.lcd.width, self.machine.lcd.height, self.machine.lcd.to_rgb888())
        messagebox.showinfo("Screenshot Saved", f"Saved LCD framebuffer to:\n{p}")

    def _on_export(self) -> None:
        if self.machine.firmware is None:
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

    def _periodic_lcd_refresh(self) -> None:
        if self.machine.lcd.dirty:
            self._render_lcd()
            self.machine.lcd.dirty = False
        self.after(200, self._periodic_lcd_refresh)

    def _render_lcd(self) -> None:
        ppm = self.machine.lcd.to_ppm_bytes()
        img = tk.PhotoImage(data=ppm, format="PPM")
        scale = max(1, min(3, int(self._scale.get())))
        if scale > 1:
            img = img.zoom(scale, scale)
        self._lcd_photo = img
        self.lcd_label.config(image=self._lcd_photo)
        st = self.machine.lcd.stats()
        self.var_lcd_stats.set(
            f"LCD: px={st['pixel_writes']} non_black={st['non_black_pixels']} "
            f"frames={st['frame_updates']} disp={'ON' if st['display_on'] else 'OFF'}"
        )

    def _set_text(self, widget: tk.Text, content: str) -> None:
        widget.config(state=tk.NORMAL)
        widget.delete("1.0", tk.END)
        widget.insert(tk.END, content)
        widget.config(state=tk.DISABLED)

    def _refresh_all(self) -> None:
        res = self.machine.last_result
        perf = self.machine.perf_stats()
        if self.machine.firmware is None:
            self.var_status.set("IDLE (no firmware loaded)")
        elif res is None:
            self.var_status.set(
                f"READY | PC: 0x{self.machine.firmware.entry_point:08X} | Engine: {self.machine.cpu.engine_name}"
            )
        else:
            self.var_status.set(
                f"{res.stop_reason} | PC: 0x{res.stop_pc:08X} | "
                f"Insns: {perf['instructions']} ({perf['insns_per_sec']}/s) | "
                f"Wall: {perf['wall_s']}s | MMIO: {perf['mmio_total']} | "
                f"FPGA burst: {perf['fpga_burst_bytes']} B"
            )

        regs = self.machine.registers()
        self._set_text(self.reg_text, "\n".join(f"{k:<5s}: 0x{v:08X}" for k, v in regs.items()))
        events = self.machine.tracer.mmio_events[-400:]
        self._set_text(
            self.mmio_text,
            "\n".join(e.format_line() for e in events) if events else f"(trace_level={self.machine.tracer.trace_level}: no buffered MMIO events)",
        )
        uart = self.machine.tracer.uart_output
        self._set_text(self.uart_text, uart if uart else "(no UART output yet)")
        self._render_lcd()
        self._refresh_memory()

    def _refresh_memory(self) -> None:
        if self.machine.firmware is None:
            self._set_text(self.mem_text, "(load firmware to inspect memory)")
            return
        try:
            addr = int(self.var_mem_addr.get(), 0)
            length = max(16, min(4096, int(self.var_mem_len.get(), 0)))
            self._set_text(self.mem_text, _format_hexdump(addr, self.machine.read_memory(addr, length)))
        except Exception as exc:
            self._set_text(self.mem_text, f"Cannot read memory: {exc}")


def launch_gui(
    *,
    initial_firmware: str | None = None,
    board_name: str = "v10.1.1-iii",
    nor_flash_path: str | None = None,
    strict_mmio: bool = True,
    trace_level: str = "uart-only",
    signal: str = "sine",
    expected_sha256: str | None = None,
) -> None:
    app = DebuggerApp(
        initial_firmware=initial_firmware,
        board_name=board_name,
        nor_flash_path=nor_flash_path,
        strict_mmio=strict_mmio,
        trace_level=trace_level,
        signal=signal,
        expected_sha256=expected_sha256,
    )
    app.mainloop()
