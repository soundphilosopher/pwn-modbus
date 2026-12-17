"""Tests for the heat-pump thermal simulation."""

from __future__ import annotations

from pwn_modbus.heatpump import registers as reg
from pwn_modbus.heatpump.simulation import Simulation
from pwn_modbus.sunspec.store import RegisterStore


def _store() -> RegisterStore:
    return RegisterStore(reg)


def _run(sim: Simulation, ticks: int, dt: float = 1.0) -> None:
    for _ in range(ticks):
        sim.tick(dt)


def test_heating_raises_room_temperature():
    s = _store()
    s.set_scaled("Set_Room", 24.0)  # well above the starting 20.5
    sim = Simulation(s, seed=1)
    sim.dhw = 62.0  # tank already full, so the compressor services the room (DHW has priority)
    start = sim.room
    _run(sim, 120)
    assert sim.room > start
    assert s.get_scaled("T_room") > start


def test_dhw_reheats_toward_setpoint():
    s = _store()
    sim = Simulation(s, seed=2)
    sim.dhw = 45.0
    _run(sim, 120)
    assert sim.dhw > 45.0


def test_cop_in_sane_range():
    s = _store()
    sim = Simulation(s, seed=3)
    _run(sim, 60)
    cop = s.get_scaled("COP")
    assert 1.0 <= cop <= 6.0


def test_sg_blocked_stops_the_compressor():
    s = _store()
    s.set_scaled("Set_Room", 24.0)  # real heat demand …
    s.set_point("SG1", 1)  # … but SG Ready = blocked
    s.set_point("SG2", 0)
    sim = Simulation(s, seed=4)
    _run(sim, 60)
    assert sim.compressor_on is False
    assert s.get_point("CompState") == reg.CS_OFF
    assert s.get_point("SGState") == reg.SG_BLOCKED


def test_frost_protection_overrides_off():
    s = _store()
    s.set_point("OnOff", 0)  # user switched it off …
    s.set_scaled("Frost_Thr", 25.0)  # … but room (20.5) is under the frost threshold
    sim = Simulation(s, seed=5)
    _run(sim, 60)
    assert sim.compressor_on is True


def test_frost_damage_flag_when_protection_disabled_and_freezing():
    s = _store()
    s.set_point("OnOff", 0)
    s.set_point("Frost_Ena", 0)
    sim = Simulation(s, seed=6)
    sim.room = -1.0  # already below freezing, no protection
    sim.tick(1.0)
    assert s.get_point("Evt") & reg.EVT_FROST_DAMAGE
