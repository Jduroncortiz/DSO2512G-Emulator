#!/usr/bin/env python3
"""External Python client for DSO2512G-Emulator loopback TCP USB bridge.

Supports both legacy PROTO=2 `#WAV3,1` replies (`DT_PS=800000`) and FW-DEV-03-R1
replies (`DT_PS=NA`, `DT_INF_PS=...`, `DEC=...`, `RATE_HZ=...`, milli-Hz FFT fields).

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
    dt_ps = fields.get("DT_PS")
    dt_inf_ps = fields.get("DT_INF_PS")
    dec = fields.get("DEC")
    rate_hz = fields.get("RATE_HZ")
    x_axis = "time_ps" if (dt_ps and dt_ps not in ("NA", "0")) else "sample_index"
    return {
        "ok": True,
        "count": fields.get("CNT"),
        "encoding": fields.get("ENC"),
        "len_bytes": len(raw_bytes),
        "min": min(raw_bytes) if raw_bytes else None,
        "max": max(raw_bytes) if raw_bytes else None,
        "dec": dec,
        "rate_hz": rate_hz,
        "dt_ps": dt_ps,
        "dt_inf_ps": dt_inf_ps,
        "x_axis": x_axis,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="DSO2512G-Emulator external TCP USB client")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=15120)
    args = parser.parse_args()

    with socket.create_connection((args.host, args.port), timeout=60.0) as sock:
        for cmd in ("#VER", "#STATUS", "#SET?", "#MEASX,A", "#MATH?", "#FFT?", "#FREEZE"):
            print(f"> {cmd}\n< {send_cmd(sock, cmd)}")
        wav = send_cmd(sock, "#WAV3,1")
        print(f"> #WAV3,1\n< {wav[:120]}... ({len(wav)} chars)")
        print("  Decoded:", decode_wav3(wav))
        print(f"> #UNFREEZE\n< {send_cmd(sock, '#UNFREEZE')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
