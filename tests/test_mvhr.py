"""Tests for the MVHR ventilation simulation and control/safety."""

from __future__ import annotations

import pytest

from pwn_modbus import config
from pwn_modbus.gateway.modbus_client import decode_mvhr
from pwn_modbus.mvhr import control
from pwn_modbus.mvhr import registers as reg
from pwn_modbus.mvhr.simulation import Simulation
from pwn_modbus.sunspec.store import RegisterStore


def _store() -> RegisterStore:
    return RegisterStore(reg)


def _run(sim: Simulation, ticks: int, dt: float = 1.0) -> None:
    for _ in range(ticks):
        sim.tick(dt)


def test_ventilation_off_lets_co2_climb():
    s = _store()
    s.set_point("OnOff", 0)
    sim = Simulation(s, seed=1)
    start = sim.co2
    _run(sim, 100)
    assert sim.co2 > start + 100
    assert s.get_point("CO2") > start


def test_auto_ventilation_clears_co2():
    s = _store()
    sim = Simulation(s, seed=2)
    sim.co2 = 1600.0  # start stuffy
    _run(sim, 200)
    assert sim.co2 < 1600.0  # demand boost pulled it down


def test_overspeed_flag():
    s = _store()
    s.set_point("Mode", reg.VM_MANUAL)
    s.set_point("FanLevel", 200)
    sim = Simulation(s, seed=3)
    sim.tick(1.0)
    assert s.get_point("Evt") & reg.EVT_FAN_OVERSPEED
    assert s.get_point("FanSupply") > reg.VM_AUTO + 3500  # above nominal max rpm


def test_frost_protection_off_ices_the_exchanger():
    s = _store()
    s.set_point("Frost_Ena", 0)
    s.set_scaled("Frost_Thr", 10.0)  # anything below 10C ices -> always, in winter
    sim = Simulation(s, seed=4)
    sim.elapsed = 0.0
    _run(sim, 3)
    assert s.get_point("HeatRecov") == 30
    assert s.get_point("Evt") & reg.EVT_FROST_RISK


def test_safety_clamp_restores_envelope(monkeypatch):
    monkeypatch.setattr(config, "SAFETY_CLAMP", True)
    s = _store()
    s.set_point("FanLevel", 200)
    s.set_point("Frost_Ena", 0)
    ctl = control.resolve(s)
    assert ctl.clamped is True
    assert ctl.fan_level == control.MAX_FAN_PCT
    assert ctl.frost_ena is True


def test_decode_exposes_co2_and_risks():
    s = _store()
    s.set_point("OnOff", 0)
    sim = Simulation(s, seed=5)
    _run(sim, 500)  # long enough to cross the CO2_HIGH threshold
    d = decode_mvhr(s)
    assert d["co2_ppm"] > 1500
    assert "CO2_HIGH" in d["risks"]
    assert d["on"] is False


def test_fan_level_scales_power():
    s = _store()
    s.set_point("Mode", reg.VM_MANUAL)
    s.set_point("FanLevel", 100)
    sim = Simulation(s, seed=6)
    sim.tick(1.0)
    assert s.get_point("P_elec") == pytest.approx(config.MVHR_FAN_MAX_W, abs=1)
