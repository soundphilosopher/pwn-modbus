"""Tests for the UPS simulation and control/safety."""

from __future__ import annotations

from pwn_modbus import config
from pwn_modbus.gateway.modbus_client import decode_ups
from pwn_modbus.sunspec.store import RegisterStore
from pwn_modbus.ups import control
from pwn_modbus.ups import registers as reg
from pwn_modbus.ups.simulation import Simulation


def _store() -> RegisterStore:
    return RegisterStore(reg)


def _run(sim: Simulation, ticks: int, dt: float = 1.0) -> None:
    for _ in range(ticks):
        sim.tick(dt)


def test_online_keeps_battery_full_and_output_live():
    s = _store()
    sim = Simulation(s, seed=1)
    _run(sim, 30)
    assert s.get_point("Status") == reg.US_ONLINE
    assert s.get_point("BattCharge") == 100
    assert s.get_point("OutputV") > 200


def test_kill_output_cuts_the_load():
    s = _store()
    s.set_point("Output_Ena", 0)
    sim = Simulation(s, seed=2)
    sim.tick(1.0)
    assert s.get_point("OutputV") == 0
    assert s.get_point("Status") == reg.US_OUTPUT_OFF
    assert s.get_point("Evt") & reg.EVT_OUTPUT_OFF


def test_drain_empties_the_battery():
    s = _store()
    s.set_point("Charger_Ena", 0)
    s.set_point("SelfTest", 1)  # the attack: run on battery, never recharge
    sim = Simulation(s, seed=3)
    start = sim.charge
    _run(sim, 200, dt=10.0)
    assert sim.charge < start
    evt = s.get_point("Evt")
    assert evt & reg.EVT_ON_BATTERY
    assert evt & reg.EVT_CHARGER_OFF


def test_low_battery_flag_raises():
    s = _store()
    s.set_point("Charger_Ena", 0)
    s.set_point("SelfTest", 1)
    sim = Simulation(s, seed=4)
    sim.charge = 25.0
    _run(sim, 300, dt=10.0)
    assert s.get_point("BattCharge") < s.get_point("LowBatt_Thr")
    assert s.get_point("Evt") & reg.EVT_LOW_BATTERY


def test_safety_clamp_forces_charger_and_alarm_on(monkeypatch):
    monkeypatch.setattr(config, "SAFETY_CLAMP", True)
    s = _store()
    s.set_point("Charger_Ena", 0)
    s.set_point("Alarm_Ena", 0)
    ctl = control.resolve(s)
    assert ctl.clamped is True
    assert ctl.charger_ena is True
    assert ctl.alarm_ena is True


def test_decode_exposes_battery_and_risks():
    s = _store()
    s.set_point("Charger_Ena", 0)
    s.set_point("SelfTest", 1)
    sim = Simulation(s, seed=5)
    _run(sim, 50, dt=5.0)
    d = decode_ups(s)
    assert d["on_battery"] is True
    assert d["charger_enabled"] is False
    assert "CHARGER_OFF" in d["risks"]
    assert 0 <= d["battery_pct"] <= 100
