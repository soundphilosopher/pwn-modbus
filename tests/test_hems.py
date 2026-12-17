"""Tests for the gateway's home-energy manager (SG Ready from PV surplus)."""

from __future__ import annotations

import asyncio

from pwn_modbus import config
from pwn_modbus.gateway import api
from pwn_modbus.heatpump import registers as reg


class _FakeLink:
    def __init__(self) -> None:
        self.writes: list[tuple[str, int]] = []

    async def write_raw(self, name: str, value: int) -> None:
        self.writes.append((name, value))


def _run_hems(solar: dict, heatpump: dict):
    link = _FakeLink()
    asyncio.run(api._run_hems({"heatpump": link}, solar, heatpump))
    return link.writes


def test_high_surplus_encourages():
    solar = {"ac_power_w": 8000.0, "load_w": 1000.0}  # 7 kW surplus
    hp = {"sg_state": reg.SG_NORMAL}
    writes = _run_hems(solar, hp)
    assert ("SG1", 0) in writes
    assert ("SG2", 1) in writes  # encouraged


def test_low_surplus_returns_to_normal():
    solar = {"ac_power_w": 1200.0, "load_w": 1000.0}  # only 200 W surplus
    hp = {"sg_state": reg.SG_ENCOURAGED}
    writes = _run_hems(solar, hp)
    assert ("SG2", 0) in writes  # back to normal


def test_no_change_when_already_correct():
    solar = {"ac_power_w": 8000.0, "load_w": 1000.0}
    hp = {"sg_state": reg.SG_ENCOURAGED}  # already encouraged
    assert _run_hems(solar, hp) == []


def test_backs_off_when_externally_blocked():
    solar = {"ac_power_w": 8000.0, "load_w": 1000.0}
    hp = {"sg_state": reg.SG_BLOCKED}  # attacker / manual override
    assert _run_hems(solar, hp) == []


def test_disabled_hems_writes_nothing(monkeypatch):
    monkeypatch.setattr(config, "HEMS_ENABLE", False)
    solar = {"ac_power_w": 8000.0, "load_w": 1000.0}
    hp = {"sg_state": reg.SG_NORMAL}
    assert _run_hems(solar, hp) == []
