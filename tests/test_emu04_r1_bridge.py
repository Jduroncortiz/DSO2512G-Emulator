"""Targeted EMU-04-R1 tests for loopback TcpUsbBridge and external client decode_wav3."""

import socket
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "examples"))

from dso_emu.bus import MemoryBus
from dso_emu.debug import ExecutionTracer
from dso_emu.soc.usb_musb import UsbMusbPeripheral
from dso_emu.usb import TcpUsbBridge, VirtualUsbHost
from usb_client_demo import decode_wav3, send_cmd


def test_tcp_bridge_forwards_to_musb_fifos_and_serializes() -> None:
    tracer = ExecutionTracer()
    bus = MemoryBus(tracer, strict_mmio=True)
    musb = UsbMusbPeripheral()
    bus.register(musb)
    host = VirtualUsbHost(musb)

    def _fake_fw_poll(_n: int) -> None:
        # Simulate firmware reading EP1 OUT FIFO and replying on EP1 IN FIFO
        bus.handle_write(0x01C13042, 1, 1, 0x80000000)
        if bus.handle_read(0x01C13086, 2, 0x80000000) & 0x01:
            cnt = bus.handle_read(0x01C13088, 2, 0x80000000)
            req = bytes(bus.handle_read(0x01C13004, 1, 0x80000000) for _ in range(cnt)).decode("ascii").strip()
            bus.handle_write(0x01C13086, 2, 0, 0x80000000)
            reply = f"#OK,ECHO,{req}\n".encode("ascii")
            for b in reply:
                bus.handle_write(0x01C13004, 1, b, 0x80000000)
            bus.handle_write(0x01C13082, 2, 0x0001, 0x80000000)

    bridge = TcpUsbBridge(host, _fake_fw_poll, host="127.0.0.1", port=0)
    port = bridge.start()
    try:
        results: list[str] = []

        def _client(cmd: str) -> None:
            with socket.create_connection(("127.0.0.1", port), timeout=5.0) as s:
                results.append(send_cmd(s, cmd))

        t1 = threading.Thread(target=_client, args=("#VER",))
        t2 = threading.Thread(target=_client, args=("#STATUS",))
        t1.start()
        t2.start()
        t1.join(timeout=5.0)
        t2.join(timeout=5.0)
        assert sorted(results) == ["#OK,ECHO,#STATUS", "#OK,ECHO,#VER"]
        assert bridge.requests_served == 2
    finally:
        bridge.stop()


def test_decode_wav3_helper() -> None:
    sample_hex = bytes([64, 128, 192]).hex().upper()
    reply = f"#OK,WAV3,1,ENC=U8OFF128,CNT=3,DT_PS=800000,DATA={sample_hex}"
    dec = decode_wav3(reply)
    assert dec["ok"] is True
    assert dec["len_bytes"] == 3
    assert dec["min"] == 64
    assert dec["max"] == 192
    assert dec["x_axis"] == "time_ps"

    # FW-DEV-03-R1 decimated reply: DT_PS=NA, DT_INF_PS present -> x_axis falls back to sample_index
    reply_r1 = f"#OK,WAV3,1,ENC=U8OFF128,CNT=3,DEC=10,RATE_HZ=12500000,DT_PS=NA,DT_INF_PS=800000,DATA={sample_hex}"
    dec_r1 = decode_wav3(reply_r1)
    assert dec_r1["ok"] is True
    assert dec_r1["dec"] == "10"
    assert dec_r1["rate_hz"] == "12500000"
    assert dec_r1["dt_ps"] == "NA"
    assert dec_r1["dt_inf_ps"] == "800000"
    assert dec_r1["x_axis"] == "sample_index"
