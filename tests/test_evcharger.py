"""Tests for the EV-charger (EVSE) simulation and control/safety."""

from __future__ import annotations

from pwn_modbus import config
from pwn_modbus.evcharger import control
from pwn_modbus.evcharger import registers as reg
from pwn_modbus.evcharger.simulation import TRIP_DWELL_S, Simulation
from pwn_modbus.gateway.modbus_client import decode_evcharger
from pwn_modbus.sunspec.store import RegisterStore


def _store() -> RegisterStore:
    return RegisterStore(reg)


def _run(sim: Simulation, ticks: int, dt: float = 1.0) -> None:
    for _ in range(ticks):
        sim.tick(dt)


def test_charges_under_budget_with_no_flags():
    s = _store()
    sim = Simulation(s, seed=1)
    _run(sim, 10)
    assert s.get_point("State") == reg.ES_CHARGING
    assert s.get_point("Evt") == 0
    assert s.get_point("Power") > 0
    # Default 16 A on 3 phases at 230 V ≈ 11 kW.
    assert 10000 < s.get_point("Power") < 12000


def test_stop_suspends_charging():
    s = _store()
    s.set_point("ChargeEnable", 0)
    sim = Simulation(s, seed=2)
    _run(sim, 5)
    assert s.get_scaled("Current") == 0.0
    assert s.get_point("Power") == 0
    assert s.get_point("State") == reg.ES_SUSPENDED


def test_throttle_limits_current():
    s = _store()
    s.set_scaled("Cur_Set", 6.0)  # the attack: pin to the minimum
    sim = Simulation(s, seed=3)
    _run(sim, 10)
    assert abs(s.get_scaled("Current") - 6.0) < 0.6
    assert s.get_point("State") == reg.ES_CHARGING
    assert s.get_point("Evt") == 0


def test_overload_raises_flags_before_the_breaker_trips():
    s = _store()
    s.set_point("DLM_Ena", 0)  # defeat load management
    s.set_scaled("Cur_Set", 32.0)  # above the 25 A supply budget
    sim = Simulation(s, seed=4)
    _run(sim, 2)  # less than the trip dwell
    evt = s.get_point("Evt")
    assert evt & reg.EVT_OVERLOAD
    assert evt & reg.EVT_DLM_DEFEATED
    assert not (evt & reg.EVT_BREAKER_TRIP)


def test_overload_trips_the_breaker():
    s = _store()
    s.set_point("DLM_Ena", 0)
    s.set_scaled("Cur_Set", 32.0)
    sim = Simulation(s, seed=5)
    _run(sim, int(TRIP_DWELL_S) + 4)
    assert s.get_point("Evt") & reg.EVT_BREAKER_TRIP
    assert s.get_point("State") == reg.ES_FAULT
    assert s.get_scaled("Current") == 0.0


def test_breaker_trip_clears_once_the_attack_is_undone():
    s = _store()
    s.set_point("DLM_Ena", 0)
    s.set_scaled("Cur_Set", 32.0)
    sim = Simulation(s, seed=6)
    _run(sim, int(TRIP_DWELL_S) + 4)
    assert sim.tripped is True
    # Restore safe settings; the breaker should reset and charging resume.
    s.set_point("DLM_Ena", 1)
    s.set_scaled("Cur_Set", 16.0)
    _run(sim, 3)
    assert sim.tripped is False
    assert s.get_point("State") == reg.ES_CHARGING


def test_safety_clamp_restores_the_envelope(monkeypatch):
    monkeypatch.setattr(config, "SAFETY_CLAMP", True)
    s = _store()
    s.set_point("DLM_Ena", 0)
    s.set_scaled("Cur_Set", 32.0)
    ctl = control.resolve(s)
    assert ctl.clamped is True
    assert ctl.dlm is True
    assert ctl.offered_a <= config.EVSE_SUPPLY_A


def test_decode_exposes_state_and_controls():
    s = _store()
    sim = Simulation(s, seed=7)
    _run(sim, 10)
    d = decode_evcharger(s)
    assert d["charging"] is True
    assert d["state_name"] == "CHARGING"
    assert d["dlm_enabled"] is True
    assert d["current_limit_a"] == s.get_scaled("Cur_Set")
