"""Tests for firmware image loader (SHA-256 verification, raw .bin, .EXE header stripping)."""

import hashlib
from pathlib import Path

import pytest

from dso_emu.loader import load_firmware


def test_load_raw_bin_and_verify_sha256(tmp_path: Path) -> None:
    payload = b"\x00\x00\xa0\xe1" * 4  # 4 ARM NOPs
    fw = tmp_path / "test.bin"
    fw.write_bytes(payload)
    expected = hashlib.sha256(payload).hexdigest()

    img = load_firmware(fw, base_addr=0x80000000, expected_sha256=expected)
    assert img.format == "raw-bin"
    assert img.sha256 == expected
    assert img.sha256_verified is True
    assert img.entry_point == 0x80000000
    assert img.segments[0].data == payload


def test_load_raw_bin_sha256_mismatch_raises(tmp_path: Path) -> None:
    fw = tmp_path / "bad.bin"
    fw.write_bytes(b"\x00\x00\xa0\xe1")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_firmware(fw, expected_sha256="0" * 64)


def test_load_boot0_exe_header_stripped_in_memory(tmp_path: Path) -> None:
    header = (b"\xff" * 8) + b".EXE" + (b"\x00" * 8) + b"EXEC" + (b"\x00" * 8)
    body = b"\x00\x00\xa0\xe1" * 2
    fw = tmp_path / "wrapped.bin"
    fw.write_bytes(header + body)

    img = load_firmware(fw, base_addr=0x80000000)
    assert img.segments[0].data == body
    assert any(".EXE/EXEC" in note for note in img.notes)
    # Original file remains untouched
    assert fw.read_bytes() == header + body
