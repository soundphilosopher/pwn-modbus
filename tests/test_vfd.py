"""Tests for the VFD water-pump simulation and control/safety."""

from __future__ import annotations

from pwn_modbus import config
from pwn_modbus.gateway.modbus_client import decode_vfd
from pwn_modbus.sunspec.store import RegisterStore
from pwn_modbus.vfd import control
from pwn_modbus.vfd import registers as reg
from pwn_modbus.vfd.simulation import OVERPRESSURE_BAR, Simulation


def _store() -> RegisterStore:
    return RegisterStore(reg)


def _run(sim: Simulation, ticks: int, dt: float = 1.0) -> None:
    for _ in range(ticks):
        sim.tick(dt)


def test_auto_holds_pressure_setpoint():
    s = _store()
    sim = Simulation(s, seed=1)
    _run(sim, 120)
    target = s.get_scaled("Pressure_Set")
    assert abs(sim.pressure - target) < 1.0  # controller settles near 3 bar
    assert s.get_point("RunState") == reg.RS_RUNNING


def test_stop_cuts_flow_and_pressure():
    s = _store()
    s.set_point("RunStop", 0)
    sim = Simulation(s, seed=2)
    sim.pressure = 3.0
    _run(sim, 60)
    assert sim.pressure < 0.2
    assert s.get_scaled("Flow") == 0.0
    assert s.get_point("RunState") == reg.RS_STOPPED


def test_overpressure_deadheads_the_pump():
    s = _store()
    s.set_point("Mode", reg.PM_MANUAL)
    s.set_scaled("Freq_Max", 70.0)  # attacker lifts the ceiling past rated 50 Hz
    s.set_scaled("Freq_Set", 70.0)
    # Starve the pump of demand so it runs against a closed valve.
    config_mean = config.VFD_DEMAND_MEAN_LPM
    config_swing = config.VFD_DEMAND_SWING_LPM
    try:
        config.VFD_DEMAND_MEAN_LPM = 0.0
        config.VFD_DEMAND_SWING_LPM = 0.0
        sim = Simulation(s, seed=3)
        _run(sim, 120)
    finally:
        config.VFD_DEMAND_MEAN_LPM = config_mean
        config.VFD_DEMAND_SWING_LPM = config_swing
    assert sim.pressure > OVERPRESSURE_BAR
    assert s.get_point("Evt") & reg.EVT_OVERPRESSURE


def test_shortcycle_when_min_run_zeroed():
    s = _store()
    s.set_point("MinRun_s", 0)  # the attack: no anti-short-cycle dwell
    s.set_scaled("Pressure_Set", 3.0)
    sim = Simulation(s, seed=4)
    # Nudge pressure above and below the band repeatedly by running long enough.
    _run(sim, 200)
    assert s.get_point("Evt") & reg.EVT_SHORT_CYCLE


def test_safety_clamp_restores_envelope(monkeypatch):
    monkeypatch.setattr(config, "SAFETY_CLAMP", True)
    s = _store()
    s.set_scaled("Freq_Max", 70.0)
    s.set_scaled("Freq_Set", 70.0)
    s.set_point("MinRun_s", 0)
    ctl = control.resolve(s)
    assert ctl.clamped is True
    assert ctl.freq_max == control.RATED_HZ
    assert ctl.freq_set <= control.RATED_HZ
    assert ctl.min_run_s == control.SAFE_MIN_RUN_S


def test_decode_exposes_pressure_and_state():
    s = _store()
    sim = Simulation(s, seed=5)
    _run(sim, 60)
    d = decode_vfd(s)
    assert d["running"] is True
    assert d["run_state_name"] == "RUNNING"
    assert d["pressure_bar"] >= 0.0
    assert d["pressure_setpoint_bar"] == s.get_scaled("Pressure_Set")
