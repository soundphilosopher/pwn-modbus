"""Unit tests for the SunSpec codec and store — pure, no network."""

from __future__ import annotations

import pytest

from pwn_modbus.sunspec import codec
from pwn_modbus.sunspec.store import SunSpecStore


@pytest.mark.parametrize("value", [0, 1, 1234, 65535])
def test_u16_roundtrip(value):
    assert codec.decode_u16(codec.encode_u16(value)) == value


@pytest.mark.parametrize("value", [0, 1, -1, 32767, -32768, -1234])
def test_i16_roundtrip(value):
    assert codec.decode_i16(codec.encode_i16(value)) == value


@pytest.mark.parametrize("value", [0, 1, 70000, 0xFFFFFFFF])
def test_u32_roundtrip(value):
    regs = codec.encode_u32(value)
    assert len(regs) == 2
    assert codec.decode_u32(regs) == value


@pytest.mark.parametrize("value", [0, 1, -1, 2_000_000_000, -2_000_000_000])
def test_i32_roundtrip(value):
    assert codec.decode_i32(codec.encode_i32(value)) == value


def test_u32_is_big_endian_word_order():
    # 0x0001_0002 -> high word 1, low word 2
    assert codec.encode_u32(0x00010002) == [1, 2]


def test_acc32_is_u32():
    assert codec.decode_acc32(codec.encode_acc32(123456)) == 123456


@pytest.mark.parametrize("text", ["", "A", "SunnyFab Energy", "SF10K-DEMO-0001"])
def test_string_roundtrip(text):
    regs = codec.encode_string(text, 16)
    assert len(regs) == 16
    assert codec.decode_string(regs) == text


def test_string_truncates_to_width():
    regs = codec.encode_string("X" * 100, 4)
    assert len(regs) == 4
    assert codec.decode_string(regs) == "X" * 8


def test_scale_factor_apply_and_inverse():
    assert codec.apply_sf(2300, -1) == pytest.approx(230.0)
    assert codec.apply_sf(5000, -2) == pytest.approx(50.0)
    assert codec.to_raw(230.0, -1) == 2300
    assert codec.to_raw(50.0, -2) == 5000


def test_marker():
    regs = codec.encode_marker()
    assert codec.is_marker(regs)
    assert not codec.is_marker([0, 0])
    # The marker spells "SunS" in ASCII.
    assert bytes([regs[0] >> 8, regs[0] & 0xFF, regs[1] >> 8, regs[1] & 0xFF]) == b"SunS"


def test_store_seeds_identity_and_marker():
    s = SunSpecStore()
    assert codec.is_marker(s.read(0, 2))
    assert s.get_string("C_Mn") == "SunnyFab Energy"
    assert s.get_point("Ctl_Conn") == 1  # defaults to connected


def test_store_scaled_roundtrip():
    s = SunSpecStore()
    s.set_scaled("I_PhVphA", 234.7)  # V_SF = -1 -> 0.1 V resolution
    assert s.get_scaled("I_PhVphA") == pytest.approx(234.7, abs=0.05)
    s.set_scaled("I_W", 8123)  # W_SF = 0
    assert s.get_scaled("I_W") == pytest.approx(8123)


def test_store_write_read_window():
    s = SunSpecStore()
    s.write(0, [0xDEAD, 0xBEEF])
    assert s.read(0, 2) == [0xDEAD, 0xBEEF]
