"""Firmware image loading with SHA-256 verification and provenance recording.

Supports:
- Raw flat ARM binaries (`.bin`) loaded at a specified base address
  (default: `0x80000000` per F1C100s DRAM / stock boot0 handover convention).
- ELF32 ARM executables (`.elf`) parsed via `pyelftools`.

Does NOT distribute or modify firmware images. Records exact SHA-256 digest.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


DEFAULT_DRAM_BASE = 0x80000000
ELF_MAGIC = b"\x7fELF"


@dataclass(frozen=True)
class FirmwareSegment:
    """A loadable region placed into emulated physical memory."""

    vaddr: int
    paddr: int
    data: bytes
    memsz: int
    flags: str = "rwx"
    name: str = ""


@dataclass(frozen=True)
class FirmwareImage:
    """Verified, immutable representation of a loaded firmware image."""

    path: str
    filename: str
    format: str  # "raw-bin" or "elf32-arm"
    size_bytes: int
    sha256: str
    entry_point: int
    segments: tuple[FirmwareSegment, ...]
    expected_sha256: Optional[str] = None
    sha256_verified: Optional[bool] = None
    notes: tuple[str, ...] = field(default_factory=tuple)

    def to_metadata_dict(self) -> dict:
        return {
            "filename": self.filename,
            "format": self.format,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "entry_point": f"0x{self.entry_point:08X}",
            "segment_count": len(self.segments),
            "segments": [
                {
                    "name": s.name,
                    "paddr": f"0x{s.paddr:08X}",
                    "vaddr": f"0x{s.vaddr:08X}",
                    "filesz": len(s.data),
                    "memsz": s.memsz,
                    "flags": s.flags,
                }
                for s in self.segments
            ],
            "expected_sha256": self.expected_sha256,
            "sha256_verified": self.sha256_verified,
            "notes": list(self.notes),
        }


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().lower()


def _parse_elf(raw: bytes, path: Path, sha256: str, expected_sha256: Optional[str]) -> FirmwareImage:
    import io
    from elftools.elf.elffile import ELFFile

    elf = ELFFile(io.BytesIO(raw))
    if elf.header["e_machine"] != "EM_ARM":
        raise ValueError(f"Unsupported ELF architecture: {elf.header['e_machine']} (expected EM_ARM)")
    if not elf.little_endian:
        raise ValueError("Unsupported ELF endianness: expected little-endian ARM")
    if elf.elfclass != 32:
        raise ValueError(f"Unsupported ELF class: {elf.elfclass}-bit (expected 32-bit)")

    segments: list[FirmwareSegment] = []
    for idx, seg in enumerate(elf.iter_segments()):
        if seg["p_type"] != "PT_LOAD":
            continue
        memsz = int(seg["p_memsz"])
        if memsz == 0:
            continue
        paddr = int(seg["p_paddr"])
        vaddr = int(seg["p_vaddr"])
        data = seg.data()
        p_flags = int(seg["p_flags"])
        flags = (
            ("r" if p_flags & 4 else "-")
            + ("w" if p_flags & 2 else "-")
            + ("x" if p_flags & 1 else "-")
        )
        segments.append(
            FirmwareSegment(
                vaddr=vaddr,
                paddr=paddr,
                data=data,
                memsz=memsz,
                flags=flags,
                name=f"PT_LOAD[{idx}]",
            )
        )

    if not segments:
        raise ValueError("ELF contains no loadable PT_LOAD segments")

    verified = (sha256 == expected_sha256.lower()) if expected_sha256 else None
    entry = int(elf.header["e_entry"])
    return FirmwareImage(
        path=str(path),
        filename=path.name,
        format="elf32-arm",
        size_bytes=len(raw),
        sha256=sha256,
        entry_point=entry,
        segments=tuple(segments),
        expected_sha256=expected_sha256.lower() if expected_sha256 else None,
        sha256_verified=verified,
        notes=("Loaded from ELF32 PT_LOAD segments (entry from e_entry).",),
    )


def load_firmware(
    path: str | Path,
    *,
    base_addr: int = DEFAULT_DRAM_BASE,
    entry_point: Optional[int] = None,
    expected_sha256: Optional[str] = None,
) -> FirmwareImage:
    """Load a local ARM firmware binary or ELF and verify its SHA-256."""
    p = Path(path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Firmware file not found: {p}")

    raw = p.read_bytes()
    if not raw:
        raise ValueError(f"Firmware file is empty: {p}")

    sha = compute_sha256(raw)
    if expected_sha256 and sha != expected_sha256.lower():
        raise ValueError(
            f"SHA-256 mismatch for {p.name}: expected {expected_sha256.lower()}, got {sha}"
        )

    if raw.startswith(ELF_MAGIC):
        return _parse_elf(raw, p, sha, expected_sha256)

    # Check if someone accidentally passed a 32-byte `.EXE/EXEC` flash-header wrapped image
    notes: list[str] = []
    if len(raw) >= 0x20 and raw[0x08:0x0C] == b".EXE" and raw[0x14:0x18] == b"EXEC":
        notes.append(
            "Detected 32-byte boot0 '.EXE/EXEC' flash header. Stripping header in memory "
            "(boot0 copies hdr+0x20 to 0x80000000). Original file is untouched."
        )
        body = raw[0x20:]
    else:
        body = raw

    entry = base_addr if entry_point is None else entry_point
    seg = FirmwareSegment(
        vaddr=base_addr,
        paddr=base_addr,
        data=body,
        memsz=len(body),
        flags="rwx",
        name="raw_image",
    )
    verified = (sha == expected_sha256.lower()) if expected_sha256 else None
    notes.append(f"Raw binary mapped flat at 0x{base_addr:08X} ({len(body)} bytes).")
    return FirmwareImage(
        path=str(p),
        filename=p.name,
        format="raw-bin",
        size_bytes=len(raw),
        sha256=sha,
        entry_point=entry,
        segments=(seg,),
        expected_sha256=expected_sha256.lower() if expected_sha256 else None,
        sha256_verified=verified,
        notes=tuple(notes),
    )
