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


def _run_hems(heatpump: dict, surplus: float):
    link = _FakeLink()
    asyncio.run(api._run_hems({"heatpump": link}, heatpump, surplus))
    return link.writes


def test_high_surplus_encourages():
    writes = _run_hems({"sg_state": reg.SG_NORMAL}, 7000.0)
    assert ("SG1", 0) in writes
    assert ("SG2", 1) in writes  # encouraged


def test_low_surplus_returns_to_normal():
    writes = _run_hems({"sg_state": reg.SG_ENCOURAGED}, 200.0)
    assert ("SG2", 0) in writes  # back to normal


def test_no_change_when_already_correct():
    assert _run_hems({"sg_state": reg.SG_ENCOURAGED}, 7000.0) == []


def test_backs_off_when_externally_blocked():
    assert _run_hems({"sg_state": reg.SG_BLOCKED}, 7000.0) == []


def test_disabled_hems_writes_nothing(monkeypatch):
    monkeypatch.setattr(config, "HEMS_ENABLE", False)
    assert _run_hems({"sg_state": reg.SG_NORMAL}, 7000.0) == []


# --- surplus source + meter plausibility -------------------------------------


def test_surplus_prefers_the_meter():
    solar = {"ac_power_w": 1000.0, "load_w": 1000.0}  # inverter sees no surplus
    meter = {"export_w": 5000.0}  # but the (spoofed) meter claims 5 kW export
    assert api._surplus_w(solar, meter) == 5000.0


def test_surplus_falls_back_to_inverter_without_meter():
    solar = {"ac_power_w": 4000.0, "load_w": 1000.0}
    assert api._surplus_w(solar, None) == 3000.0


def test_home_summary_flags_implausible_meter():
    solar = {"ac_power_w": 1000.0, "load_w": 1000.0}  # expected export ~0
    hp = {"elec_w": 0.0}
    plausible = {"import_w": 0.0, "export_w": 0.0}
    lying = {"import_w": 0.0, "export_w": 6000.0}
    assert api._home_summary(solar, hp, plausible)["meter_plausible"] is True
    assert api._home_summary(solar, hp, lying)["meter_plausible"] is False


def test_spoofed_meter_fools_hems():
    """A spoofed meter reporting fake export makes the HEMS encourage the heat pump."""
    solar = {"ac_power_w": 500.0, "load_w": 1500.0}  # truly importing, no surplus
    meter = {"export_w": 8000.0}  # attacker's fake export
    writes = _run_hems({"sg_state": reg.SG_NORMAL}, api._surplus_w(solar, meter))
    assert ("SG2", 1) in writes  # boosted on fake data
