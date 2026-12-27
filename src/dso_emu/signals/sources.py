"""Virtual signal sources producing unsigned 8-bit ADC codes (128 = 0 V nominal per stock docs)."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass


class SignalSource(ABC):
    """Provides deterministic ADC sample blocks for the emulated FPGA burst port (reg 0x0A)."""

    @abstractmethod
    def sample_block(self, channel: int, start_index: int, count: int) -> bytes:
        raise NotImplementedError


class NullSignalSource(SignalSource):
    """Explicit placeholder source raising when waveform synthesis is disabled."""

    def sample_block(self, channel: int, start_index: int, count: int) -> bytes:
        raise NotImplementedError("Virtual signal source is disabled (NullSignalSource).")


@dataclass
class DcSignalSource(SignalSource):
    """Deterministic DC level (ADC code 0..255, 128 = center)."""

    ch1_code: int = 128
    ch2_code: int = 128

    def sample_block(self, channel: int, start_index: int, count: int) -> bytes:
        code = (self.ch1_code if channel == 0 else self.ch2_code) & 0xFF
        return bytes([code]) * max(0, count)


@dataclass
class SineSignalSource(SignalSource):
    """Deterministic integer-sampled sine wave per channel."""

    ch1_amp: float = 64.0
    ch1_cycles_per_1000: float = 4.0
    ch1_offset: float = 128.0
    ch2_amp: float = 48.0
    ch2_cycles_per_1000: float = 2.0
    ch2_offset: float = 128.0

    def sample_block(self, channel: int, start_index: int, count: int) -> bytes:
        if channel == 0:
            amp, cyc, off = self.ch1_amp, self.ch1_cycles_per_1000, self.ch1_offset
        else:
            amp, cyc, off = self.ch2_amp, self.ch2_cycles_per_1000, self.ch2_offset
        out = bytearray(max(0, count))
        two_pi_rate = (2.0 * math.pi * cyc) / 1000.0
        for i in range(len(out)):
            v = off + amp * math.sin(two_pi_rate * (start_index + i))
            out[i] = max(0, min(255, int(round(v))))
        return bytes(out)
