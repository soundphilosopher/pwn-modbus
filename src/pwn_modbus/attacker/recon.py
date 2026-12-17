"""Reconnaissance: what an internet scanner sees when Modbus is exposed.

Uses pwntools to open a raw TCP connection and hand-build Modbus/TCP frames — no
client library, no credentials, because Modbus has none. We confirm the port speaks
Modbus, read the SunSpec ``SunS`` marker, and decode the Common block to fingerprint
the exact device. This is the "Shodan result" that makes an exposed inverter a target.

pwntools is isolated to this module; if it is unavailable the raw-socket fallback
below behaves identically.
"""

from __future__ import annotations

import struct

from ..sunspec import codec
from ..sunspec import registers as reg

try:
    from pwn import remote  # type: ignore

    _HAVE_PWNTOOLS = True
except Exception:  # noqa: BLE001  # pragma: no cover - fallback path
    _HAVE_PWNTOOLS = False
    import socket


class _RawConn:
    """Minimal duck-typed stand-in for pwntools' remote, over a plain socket."""

    def __init__(self, host: str, port: int) -> None:
        self.sock = socket.create_connection((host, port), timeout=5)

    def send(self, data: bytes) -> None:
        self.sock.sendall(data)

    def recvn(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise EOFError("connection closed")
            buf += chunk
        return buf

    def close(self) -> None:
        self.sock.close()


def _open(host: str, port: int):
    if _HAVE_PWNTOOLS:
        return remote(host, port, timeout=5)
    return _RawConn(host, port)


def _read_registers(conn, unit: int, address: int, count: int) -> list[int]:
    """Build a Modbus/TCP read-holding-registers frame by hand and parse the reply."""
    tid = 0x0001
    pdu = struct.pack(">BHH", 0x03, address, count)  # fc=3, start, qty
    mbap = struct.pack(">HHHB", tid, 0, len(pdu) + 1, unit)  # tid, proto, len, unit
    conn.send(mbap + pdu)

    header = conn.recvn(8)  # MBAP(7) + function code(1)
    _tid, _proto, _length, _unit, fc = struct.unpack(">HHHBB", header)
    if fc & 0x80:
        conn.recvn(1)
        raise OSError(f"Modbus exception (fc=0x{fc:02x})")
    byte_count = conn.recvn(1)[0]
    data = conn.recvn(byte_count)
    return [struct.unpack(">H", data[i : i + 2])[0] for i in range(0, byte_count, 2)]


def run(host: str, port: int, unit: int = 1) -> bool:
    """Fingerprint the target. Returns True if it is an exposed SunSpec inverter."""
    tool = "pwntools" if _HAVE_PWNTOOLS else "raw socket"
    print(f"[*] recon via {tool}: connecting to {host}:{port} (Modbus/TCP, no auth)…")
    try:
        conn = _open(host, port)
    except Exception as exc:  # noqa: BLE001
        print(f"[-] cannot reach {host}:{port}: {exc}")
        print("    (in the SECURE topology the PLC is not exposed — this is expected.)")
        return False

    try:
        marker = _read_registers(conn, unit, 0, 2)
    except Exception as exc:  # noqa: BLE001
        print(f"[-] port open but no Modbus response: {exc}")
        conn.close()
        return False

    print(f"[+] port speaks Modbus. First registers: {marker}")
    if not codec.is_marker(marker):
        print("[!] no SunSpec marker — some other Modbus device.")
        conn.close()
        return False

    print('[+] SunSpec "SunS" marker present — this is a SunSpec device.')

    # Walk the Common block to extract identity (offsets from the register map).
    def field(name: str) -> str:
        p = reg.POINTS[name]
        regs = _read_registers(conn, unit, p.offset, p.width)
        return codec.decode_string(regs)

    mn, md, sn, vr = field("C_Mn"), field("C_Md"), field("C_SN"), field("C_Vr")
    inv_id = _read_registers(conn, unit, reg.POINTS["I_ID"].offset, 1)[0]
    conn.close()

    print("\n    ┌─ EXPOSED SOLAR INVERTER ─────────────────────────────")
    print(f"    │ Manufacturer : {mn}")
    print(f"    │ Model        : {md}")
    print(f"    │ Serial       : {sn}")
    print(f"    │ Firmware     : {vr}")
    print(f"    │ SunSpec model: {inv_id} (103 = three-phase inverter)")
    print("    └───────────────────────────────────────────────────────")
    print("\n[!] No authentication was required for ANY of this.")
    print("[!] Every control register is writable by anyone who reached this port.")
    return True
