"""SunSpec/Modbus value codec.

Modbus registers are 16-bit words. SunSpec packs larger types across consecutive
registers, big-endian (most significant word first). This module converts between
Python values and lists of 16-bit register words, and applies SunSpec scale factors.

These are pure functions — no network, no pymodbus — so they are trivially unit
testable. Everything here operates on plain ``list[int]`` register words.

Scale factors (SunSpec ``sunssf``): a signed exponent stored in its own register.
The real value is ``raw * 10**sf``. For example a power register reading ``1234`` with
``W_SF = 1`` represents ``12340 W``. We model this faithfully because it is one of the
things a naive attacker gets wrong and a realistic client must get right.
"""

from __future__ import annotations

# SunSpec identifier: the ASCII bytes "SunS" (0x53756E53) stored as a uint32 in the
# first two holding registers. A client confirms this marker before trusting the map.
SUNS_MARKER = 0x53756E53  # "SunS"

_U16 = 0xFFFF
_U16_SIGN = 0x8000
_U32 = 0xFFFFFFFF


# --- unsigned/signed 16-bit ------------------------------------------------------


def encode_u16(value: int) -> list[int]:
    return [value & _U16]


def decode_u16(regs: list[int]) -> int:
    return regs[0] & _U16


def encode_i16(value: int) -> list[int]:
    return [value & _U16]


def decode_i16(regs: list[int]) -> int:
    v = regs[0] & _U16
    return v - 0x10000 if v & _U16_SIGN else v


# --- unsigned/signed 32-bit (big-endian word order) ------------------------------


def encode_u32(value: int) -> list[int]:
    value &= _U32
    return [(value >> 16) & _U16, value & _U16]


def decode_u32(regs: list[int]) -> int:
    return ((regs[0] & _U16) << 16) | (regs[1] & _U16)


def encode_i32(value: int) -> list[int]:
    return encode_u32(value & _U32)


def decode_i32(regs: list[int]) -> int:
    v = decode_u32(regs)
    return v - 0x100000000 if v & 0x80000000 else v


# acc32 is an accumulator (e.g. lifetime energy Wh): an unsigned 32-bit counter.
encode_acc32 = encode_u32
decode_acc32 = decode_u32


# --- strings (SunSpec packs ASCII, 2 chars per register, NUL padded) -------------


def encode_string(value: str, regs: int) -> list[int]:
    data = value.encode("ascii", "replace")[: regs * 2].ljust(regs * 2, b"\x00")
    return [(data[i] << 8) | data[i + 1] for i in range(0, len(data), 2)]


def decode_string(regs: list[int]) -> str:
    out = bytearray()
    for r in regs:
        out.append((r >> 8) & 0xFF)
        out.append(r & 0xFF)
    return out.split(b"\x00", 1)[0].decode("ascii", "replace")


# --- scale factors ----------------------------------------------------------------


def encode_sf(exponent: int) -> list[int]:
    """A scale factor is itself a signed 16-bit register."""
    return encode_i16(exponent)


def apply_sf(raw: int, sf: int) -> float:
    """Convert a raw register integer to its real engineering value."""
    return raw * (10.0**sf)


def to_raw(value: float, sf: int) -> int:
    """Inverse of :func:`apply_sf`: engineering value -> raw register integer."""
    return round(value / (10.0**sf))


# --- SunSpec identity marker ------------------------------------------------------


def encode_marker() -> list[int]:
    return encode_u32(SUNS_MARKER)


def is_marker(regs: list[int]) -> bool:
    return len(regs) >= 2 and decode_u32(regs[:2]) == SUNS_MARKER
