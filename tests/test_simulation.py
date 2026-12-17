"""Tests for the inverter physics simulation."""

from __future__ import annotations

from pwn_modbus.plc.simulation import Simulation
from pwn_modbus.sunspec import registers as reg
from pwn_modbus.sunspec.store import SunSpecStore


def _run(sim: Simulation, ticks: int, dt: float = 1.0) -> None:
    for _ in range(ticks):
        sim.tick(dt)


def test_produces_power_during_the_day():
    s = SunSpecStore()
    sim = Simulation(s, seed=1)
    # Step to the middle of the compressed day (peak sun).
    sim.elapsed = 0.0
    _run(sim, 60)  # SIM_DAY_S default 120 -> ~noon
    assert sim.ac_w > 0
    assert s.get_point("I_St") in (reg.ST_MPPT, reg.ST_THROTTLED)
    assert s.get_scaled("I_W") > 0


def test_energy_accumulates_monotonically():
    s = SunSpecStore()
    sim = Simulation(s, seed=2)
    _run(sim, 30)
    e1 = s.get_point("I_WH")
    _run(sim, 30)
    e2 = s.get_point("I_WH")
    assert e2 >= e1
    assert e2 > 0


def test_disconnect_zeros_output():
    s = SunSpecStore()
    sim = Simulation(s, seed=3)
    _run(sim, 50)
    s.set_point("Ctl_Conn", 0)
    sim.tick(1.0)
    assert sim.ac_w == 0
    assert s.get_point("I_St") == reg.ST_OFF


def test_power_limit_throttles_output():
    s = SunSpecStore()
    sim = Simulation(s, seed=4)
    sim.elapsed = 0.0
    _run(sim, 60)  # near peak
    full = sim.ac_w
    s.set_point("Ctl_WMaxLim_Ena", 1)
    s.set_scaled("Ctl_WMaxLimPct", 10)
    sim.tick(1.0)
    assert sim.ac_w < full
    assert sim.ac_w <= 0.10 * 10000 + 1
    assert s.get_point("I_St") == reg.ST_THROTTLED


def test_low_overvoltage_trip_faults_the_plant():
    s = SunSpecStore()
    sim = Simulation(s, seed=5)
    sim.elapsed = 0.0
    _run(sim, 60)
    assert sim.ac_w > 0
    # Attacker lowers the over-voltage trip below the actual grid voltage.
    s.set_scaled("Set_VMax", 150)
    sim.tick(1.0)
    assert s.get_point("I_St") == reg.ST_FAULT
    assert sim.ac_w == 0


def test_export_is_generation_minus_load():
    s = SunSpecStore()
    sim = Simulation(s, seed=6)
    sim.elapsed = 0.0
    _run(sim, 60)
    exported = s.get_scaled("Me_Exported")
    load = s.get_scaled("Me_W")
    ac = s.get_scaled("I_W")
    assert exported >= 0
    assert abs(exported - max(0.0, ac - load)) < 5
