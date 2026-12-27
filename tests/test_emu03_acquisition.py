"""Targeted EMU-03 tests for DualChannelSignalLab and V10 FPGA acquisition state machine."""

from pathlib import Path

from dso_emu.fpga import V10FpgaModel
from dso_emu.signals import ChannelConfig, CsvSignalSource, DualChannelSignalLab


def _spi_wr(fpga: V10FpgaModel, reg: int, val: int) -> None:
    fpga.set_cs(True)
    frame = bytes([reg & 0x7F]) + val.to_bytes(4, "big")
    for b in frame:
        fpga.xfer_byte(b)
    fpga.set_cs(False)


def _spi_rd(fpga: V10FpgaModel, reg: int) -> int:
    fpga.set_cs(True)
    fpga.xfer_byte(reg | 0x80)
    raw = bytes(fpga.xfer_byte(0) for _ in range(4))
    fpga.set_cs(False)
    return int.from_bytes(raw, "big")


def test_signal_lab_independent_channels_and_clipping() -> None:
    lab = DualChannelSignalLab(
        ch1=ChannelConfig(waveform="sine", cycles_per_1000=4.0, vpp_codes=400.0, offset_codes=128.0),
        ch2=ChannelConfig(waveform="square", cycles_per_1000=2.0, vpp_codes=100.0, offset_codes=128.0),
    )
    c1 = lab.sample_block(0, 0, 500)
    c2 = lab.sample_block(1, 0, 500)
    assert min(c1) == 0 and max(c1) == 255  # clipped explicitly
    assert set(c2) == {78, 178}             # clean square wave


def test_signal_lab_all_waveforms_and_noise() -> None:
    for wf in ("dc", "sine", "square", "triangle", "sawtooth", "pulse"):
        lab = DualChannelSignalLab(
            ch1=ChannelConfig(waveform=wf, cycles_per_1000=5.0, vpp_codes=80.0, offset_codes=128.0, noise_amp=2.0)
        )
        s = lab.sample_block(0, 0, 400)
        assert len(s) == 400
        assert all(0 <= b <= 255 for b in s)


def test_csv_signal_source(tmp_path: Path) -> None:
    p = tmp_path / "wave.csv"
    p.write_text("# comment\n100,200\n150,50\n", encoding="utf-8")
    src = CsvSignalSource(p)
    assert src.sample_block(0, 0, 4) == bytes([100, 150, 100, 150])
    assert src.sample_block(1, 0, 4) == bytes([200, 50, 200, 50])


def test_fpga_state_machine_minmax_trigger_and_burst() -> None:
    lab = DualChannelSignalLab(
        ch1=ChannelConfig(waveform="sine", cycles_per_1000=4.0, vpp_codes=128.0, offset_codes=128.0),
        ch2=ChannelConfig(waveform="dc", offset_codes=128.0),
    )
    fpga = V10FpgaModel(signal_source=lab)

    # INIT
    _spi_wr(fpga, 0x01, 0x01)
    assert fpga.state == "IDLE"

    # CH1 SIG_MINMAX (0x12) -> max=192 (0xC0), min=64 (0x40)
    _spi_wr(fpga, 0x02, 0x00)
    _spi_wr(fpga, 0x01, 0x08)
    mm1 = _spi_rd(fpga, 0x12)
    assert ((mm1 >> 8) & 0xFF) == 192
    assert (mm1 & 0xFF) == 64

    # CH2 SIG_MINMAX (0x12) -> flat DC 128 (0x8080)
    _spi_wr(fpga, 0x02, 0x10)
    _spi_wr(fpga, 0x01, 0x08)
    mm2 = _spi_rd(fpga, 0x12)
    assert mm2 == 0x8080

    # Configure rising edge trigger on CH1 (lo=120, hi=140, slope=1)
    _spi_wr(fpga, 0x05, (1 << 17) | (140 << 8) | 120)
    # START capture (0x40) -> ARMED -> TRIGGERED
    _spi_wr(fpga, 0x01, 0x40)
    assert fpga.state == "TRIGGERED"
    status = _spi_rd(fpga, 0x0F)
    assert status & 0x01  # triggered bit 0 set
    tpos = _spi_rd(fpga, 0x09)
    assert tpos >= 1024

    # LATCH readout prep (0x10) -> STATUS bit 1 set (DONE)
    _spi_wr(fpga, 0x01, 0x10)
    assert fpga.state == "DONE"
    assert _spi_rd(fpga, 0x0F) & 0x02

    # Coherent 0x8A burst read from captured CH1 ring buffer
    _spi_wr(fpga, 0x02, 0x00)  # select CH1
    _spi_wr(fpga, 0x03, 0)
    fpga.set_cs(True)
    fpga.xfer_byte(0x8A)
    burst = bytes(fpga.xfer_byte(0) for _ in range(300))
    fpga.set_cs(False)
    assert fpga.burst_bytes_served == 300
    assert max(burst) == 192 and min(burst) == 64
