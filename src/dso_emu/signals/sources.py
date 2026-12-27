"""Virtual CH1/CH2 analog signal laboratory (distinct from digital FPGA logic).

Outputs unsigned 8-bit quantized ADC codes `[0..255]` (`128` = nominal center).
Does NOT claim physically accurate analog bandwidth, gain, noise, or calibration.
"""

from __future__ import annotations

import csv
import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

WAVEFORMS = ("dc", "sine", "square", "triangle", "sawtooth", "pulse")


class SignalSource(ABC):
    """Provides deterministic quantized 8-bit ADC sample blocks per channel."""

    @abstractmethod
    def sample_block(self, channel: int, start_index: int, count: int) -> bytes:
        raise NotImplementedError


class NullSignalSource(SignalSource):
    """Explicit placeholder source raising when waveform synthesis is disabled."""

    def sample_block(self, channel: int, start_index: int, count: int) -> bytes:
        raise NotImplementedError("Virtual signal source is disabled (NullSignalSource).")


def _det_noise(seed: int) -> float:
    """Deterministic pseudo-random value in [-1.0, 1.0] using an integer hash."""
    x = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
    x ^= (x >> 16)
    return (x / 2147483647.5) - 1.0


@dataclass
class ChannelConfig:
    """Independent configuration for one virtual analog input channel."""

    waveform: str = "sine"  # dc | sine | square | triangle | sawtooth | pulse
    cycles_per_1000: float = 4.0  # nominal frequency scaled to sample ring
    vpp_codes: float = 128.0      # peak-to-peak amplitude in ADC codes
    offset_codes: float = 128.0   # DC offset in ADC codes (128 = center)
    phase_deg: float = 0.0
    duty_cycle: float = 0.5       # used by square / pulse (0.01..0.99)
    noise_amp: float = 0.0        # deterministic additive noise amplitude (ADC codes)
    enabled: bool = True          # disabled channel outputs nominal center code (128)


@dataclass
class DualChannelSignalLab(SignalSource):
    """Independent CH1 & CH2 signal generator sharing a single sample index time base."""

    ch1: ChannelConfig = field(
        default_factory=lambda: ChannelConfig(waveform="sine", cycles_per_1000=4.0, vpp_codes=128.0, offset_codes=128.0)
    )
    ch2: ChannelConfig = field(
        default_factory=lambda: ChannelConfig(waveform="square", cycles_per_1000=2.0, vpp_codes=96.0, offset_codes=128.0)
    )

    def _eval_channel(self, cfg: ChannelConfig, start_index: int, count: int, ch_salt: int) -> bytes:
        n = max(0, count)
        if n == 0:
            return b""
        if not cfg.enabled:
            return bytes([128]) * n
        wf = cfg.waveform.lower()
        amp = cfg.vpp_codes * 0.5
        off = cfg.offset_codes
        noise = cfg.noise_amp

        if wf == "dc" and noise == 0.0:
            code = max(0, min(255, int(round(off))))
            return bytes([code]) * n

        out = bytearray(n)
        rate = cfg.cycles_per_1000 / 1000.0
        phase_cyc = cfg.phase_deg / 360.0
        duty = max(0.01, min(0.99, cfg.duty_cycle))
        two_pi = 2.0 * math.pi
        sin_fn = math.sin

        for i in range(n):
            idx = start_index + i
            t = (idx * rate + phase_cyc) % 1.0
            if wf == "dc":
                val = off
            elif wf == "sine":
                val = off + amp * sin_fn(two_pi * t)
            elif wf == "square":
                val = off + (amp if t < 0.5 else -amp)
            elif wf == "pulse":
                val = off + (amp if t < duty else -amp)
            elif wf == "triangle":
                val = off + amp * (4.0 * t - 1.0 if t < 0.5 else 3.0 - 4.0 * t)
            elif wf == "sawtooth":
                val = off + amp * (2.0 * t - 1.0)
            else:
                val = off

            if noise > 0.0:
                val += noise * _det_noise(idx ^ (ch_salt * 0x9E3779B1))

            # Explicit quantization & clipping to 8-bit unsigned ADC range
            q = int(round(val))
            out[i] = 0 if q < 0 else (255 if q > 255 else q)
        return bytes(out)

    def sample_block(self, channel: int, start_index: int, count: int) -> bytes:
        cfg = self.ch1 if channel == 0 else self.ch2
        return self._eval_channel(cfg, start_index, count, channel + 1)


@dataclass
class DcSignalSource(SignalSource):
    """Convenience DC-only source."""

    ch1_code: int = 128
    ch2_code: int = 128

    def sample_block(self, channel: int, start_index: int, count: int) -> bytes:
        code = (self.ch1_code if channel == 0 else self.ch2_code) & 0xFF
        return bytes([code]) * max(0, count)


@dataclass
class SineSignalSource(SignalSource):
    """Convenience sine-wave source."""

    ch1_amp: float = 64.0
    ch1_cycles_per_1000: float = 4.0
    ch1_offset: float = 128.0
    ch2_amp: float = 48.0
    ch2_cycles_per_1000: float = 2.0
    ch2_offset: float = 128.0

    def sample_block(self, channel: int, start_index: int, count: int) -> bytes:
        lab = DualChannelSignalLab(
            ch1=ChannelConfig("sine", self.ch1_cycles_per_1000, self.ch1_amp * 2.0, self.ch1_offset),
            ch2=ChannelConfig("sine", self.ch2_cycles_per_1000, self.ch2_amp * 2.0, self.ch2_offset),
        )
        return lab.sample_block(channel, start_index, count)


class CsvSignalSource(SignalSource):
    """Optional CSV replay source (columns: ch1[,ch2] with 0..255 ADC codes)."""

    def __init__(self, path: str | Path) -> None:
        self.ch1: list[int] = []
        self.ch2: list[int] = []
        with Path(path).open("r", encoding="utf-8", newline="") as f:
            for row in csv.reader(f):
                if not row or row[0].strip().startswith("#"):
                    continue
                try:
                    c1 = max(0, min(255, int(row[0])))
                    c2 = max(0, min(255, int(row[1]))) if len(row) > 1 else 128
                except ValueError:
                    continue
                self.ch1.append(c1)
                self.ch2.append(c2)
        if not self.ch1:
            raise ValueError(f"CSV signal file contains no valid numeric rows: {path}")

    def sample_block(self, channel: int, start_index: int, count: int) -> bytes:
        buf = self.ch1 if channel == 0 else self.ch2
        n = len(buf)
        return bytes(buf[(start_index + i) % n] for i in range(max(0, count)))
