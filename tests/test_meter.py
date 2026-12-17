"""Tests for the energy-meter simulation and its decoding."""

from __future__ import annotations

from pwn_modbus.gateway.modbus_client import decode_meter
from pwn_modbus.meter import registers as reg
from pwn_modbus.meter.simulation import Simulation
from pwn_modbus.sunspec.store import RegisterStore


def _store() -> RegisterStore:
    return RegisterStore(reg)


def _run(sim: Simulation, ticks: int, dt: float = 1.0) -> None:
    for _ in range(ticks):
        sim.tick(dt)


def test_exports_at_midday_imports_at_night():
    s = _store()
    sim = Simulation(s, seed=1)
    sim.elapsed = 60.0  # ~noon of the 120 s compressed day -> PV peak
    _run(sim, 3)
    assert s.get_scaled("P_total") < 0  # exporting

    s2 = _store()
    sim2 = Simulation(s2, seed=1)
    sim2.elapsed = 0.0  # ~midnight -> no PV
    _run(sim2, 3)
    assert s2.get_scaled("P_total") > 0  # importing


def test_ct_ratio_scales_every_reading():
    s = _store()
    sim = Simulation(s, seed=2)
    sim.elapsed = 0.0
    _run(sim, 2)
    baseline = s.get_scaled("P_total")
    s.set_scaled("CT_Ratio", 2.0)
    sim.tick(1.0)
    assert s.get_scaled("P_total") > 1.8 * baseline  # ~doubled
    assert s.get_point("Evt") & reg.EVT_MISCALIBRATED


def test_offset_can_fake_export():
    s = _store()
    sim = Simulation(s, seed=3)
    sim.elapsed = 0.0  # importing
    _run(sim, 2)
    assert s.get_scaled("P_total") > 0
    s.set_scaled("P_Offset", -8000.0)
    sim.tick(1.0)
    assert s.get_scaled("P_total") < 0  # now fakes export
    assert s.get_point("Evt") & reg.EVT_MISCALIBRATED


def test_decode_splits_import_and_export():
    s = _store()
    sim = Simulation(s, seed=4)
    sim.elapsed = 60.0
    _run(sim, 3)
    d = decode_meter(s)
    assert d["export_w"] > 0
    assert d["import_w"] == 0
    assert "REVERSE_POWER" in d["risks"]
