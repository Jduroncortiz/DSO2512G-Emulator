"""Tests for board profiles (V10 active, V9 placeholder cleanly rejected)."""

import pytest

from dso_emu.boards import BOARD_PROFILES, V10_1_1_III_PROFILE, V9_14_PROFILE_STUB
from dso_emu.machine import EmulatorMachine


def test_profiles_registered() -> None:
    assert "v10.1.1-iii" in BOARD_PROFILES
    assert "v9.14" in BOARD_PROFILES
    assert V10_1_1_III_PROFILE.implemented is True
    assert V10_1_1_III_PROFILE.fpga_spi_endianness == "big"
    assert V9_14_PROFILE_STUB.implemented is False
    assert V9_14_PROFILE_STUB.fpga_spi_endianness == "little"


def test_v9_profile_raises_not_implemented() -> None:
    with pytest.raises(NotImplementedError, match="placeholder"):
        EmulatorMachine(board_name="v9.14")
