"""Virtual signal source interface (stubbed in EMU-01; synthesis planned for EMU-02)."""

from __future__ import annotations

from abc import ABC, abstractmethod


class SignalSource(ABC):
    """Provides ADC sample codes (unsigned 8-bit, 128 = 0 V nominal per stock docs) for FPGA modeling."""

    @abstractmethod
    def sample_block(self, channel: int, count: int) -> bytes:
        raise NotImplementedError


class NullSignalSource(SignalSource):
    """Explicit placeholder source returning no fabricated waveform data.

    EMU-01 does not synthesize oscilloscope waveforms. Calling `sample_block` raises
    `NotImplementedError` so acquisition cannot silently appear validated.
    """

    def sample_block(self, channel: int, count: int) -> bytes:
        raise NotImplementedError(
            "Virtual signal synthesis is not implemented in EMU-01 (planned for EMU-02)."
        )
