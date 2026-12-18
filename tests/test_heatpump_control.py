"""Tests for heat-pump control/safety resolution and the SAFETY_CLAMP toggle."""

from __future__ import annotations

import pytest

from pwn_modbus import config
from pwn_modbus.heatpump import control
from pwn_modbus.heatpump import registers as reg
from pwn_modbus.sunspec.store import RegisterStore


def _store() -> RegisterStore:
    return RegisterStore(reg)


def test_sg_state_mapping():
    assert control.sg_state(1, 0) == reg.SG_BLOCKED
    assert control.sg_state(0, 0) == reg.SG_NORMAL
    assert control.sg_state(0, 1) == reg.SG_ENCOURAGED
    assert control.sg_state(1, 1) == reg.SG_ORDERED


def test_defaults_on_protections_enabled():
    ctl = control.resolve(_store())
    assert ctl.on is True
    assert ctl.frost_ena is True
    assert ctl.legion_ena is True
    assert ctl.clamped is False
    assert ctl.sg_state == reg.SG_NORMAL


def test_off_when_mode_off():
    s = _store()
    s.set_point("OpMode", reg.OM_OFF)
    assert control.resolve(s).on is False


def test_scald_flag_when_dhw_setpoint_too_high():
    s = _store()
    s.set_scaled("Set_DHW", 70.0)
    flags = control.setpoint_risk_flags(control.resolve(s))
    assert flags & reg.EVT_SCALD_RISK


def test_legionella_flag_when_dhw_too_low_or_cycle_off():
    s = _store()
    s.set_scaled("Set_DHW", 45.0)
    assert control.setpoint_risk_flags(control.resolve(s)) & reg.EVT_LEGIONELLA_RISK

    s = _store()
    s.set_point("Legion_Ena", 0)
    assert control.setpoint_risk_flags(control.resolve(s)) & reg.EVT_LEGIONELLA_RISK


def test_safety_clamp_restores_safe_envelope(monkeypatch):
    monkeypatch.setattr(config, "SAFETY_CLAMP", True)
    s = _store()
    s.set_scaled("Set_DHW", 75.0)  # scald
    s.set_point("MinCycle_s", 0)  # short-cycle abuse
    s.set_point("Frost_Ena", 0)  # protection disabled
    s.set_point("Legion_Ena", 0)
    ctl = control.resolve(s)
    assert ctl.clamped is True
    assert ctl.target_dhw == pytest.approx(config.DHW_SAFE_MAX_C)
    assert ctl.min_cycle_s >= control.SAFE_MIN_CYCLE_S
    assert ctl.frost_ena is True
    assert ctl.legion_ena is True
