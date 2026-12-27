#!/usr/bin/env python3
"""Minimal external Python client for DSO2512G-Emulator loopback TCP USB bridge.

Usage:
    python examples/usb_client_demo.py --host 127.0.0.1 --port 15120
"""

from __future__ import annotations

import argparse
import socket


def send_cmd(sock: socket.socket, cmd: str) -> str:
    sock.sendall((cmd + "\n").encode("ascii"))
    buf = bytearray()
    while True:
        chunk = sock.recv(8192)
        if not chunk:
            break
        buf.extend(chunk)
        if b"\n" in buf:
            break
    return buf.split(b"\n", 1)[0].decode("ascii", errors="replace").rstrip("\r")


def decode_wav3(reply: str) -> dict[str, object]:
    if not reply.startswith("#OK,WAV3"):
        return {"ok": False, "raw": reply}
    fields: dict[str, str] = {}
    for tok in reply.split(","):
        if "=" in tok:
            k, v = tok.split("=", 1)
            fields[k] = v
    raw_bytes = bytes.fromhex(fields.get("DATA", ""))
    return {
        "ok": True,
        "count": fields.get("CNT"),
        "encoding": fields.get("ENC"),
        "len_bytes": len(raw_bytes),
        "min": min(raw_bytes) if raw_bytes else None,
        "max": max(raw_bytes) if raw_bytes else None,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="DSO2512G-Emulator external TCP USB client")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=15120)
    args = parser.parse_args()

    with socket.create_connection((args.host, args.port), timeout=15.0) as sock:
        for cmd in ("#VER", "#STATUS", "#SET?", "#MEAS", "#FREEZE"):
            print(f"> {cmd}\n< {send_cmd(sock, cmd)}")
        wav = send_cmd(sock, "#WAV3,1")
        print(f"> #WAV3,1\n< {wav[:120]}... ({len(wav)} chars)")
        print("  Decoded:", decode_wav3(wav))
        print(f"> #UNFREEZE\n< {send_cmd(sock, '#UNFREEZE')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
