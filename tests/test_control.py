"""Tests for control/safety resolution, including the SAFETY_CLAMP toggle."""

from __future__ import annotations

import pytest

from pwn_modbus import config
from pwn_modbus.plc import control
from pwn_modbus.sunspec.store import SunSpecStore


def test_defaults_connected_no_limit():
    s = SunSpecStore()
    ctl = control.resolve(s)
    assert ctl.connected is True
    assert ctl.max_power_w == pytest.approx(config.SIM_PV_PEAK_W)  # WMax default caps at nameplate
    assert ctl.clamped is False


def test_disconnect():
    s = SunSpecStore()
    s.set_point("Ctl_Conn", 0)
    assert control.resolve(s).connected is False


def test_power_limit_applies_only_when_enabled():
    s = SunSpecStore()
    s.set_scaled("Ctl_WMaxLimPct", 20)
    # Not enabled yet -> no limit.
    assert control.resolve(s).max_power_w == pytest.approx(config.SIM_PV_PEAK_W)
    s.set_point("Ctl_WMaxLim_Ena", 1)
    assert control.resolve(s).max_power_w == pytest.approx(config.SIM_PV_PEAK_W * 0.20)


def test_fault_reasons():
    ctl = control.EffectiveControls(True, 10000, vmax=253, vmin=207, hzmax=51.0, clamped=False)
    assert control.fault_reason(235, 50.0, 40, ctl) is None
    assert control.fault_reason(260, 50.0, 40, ctl) == "OVERVOLTAGE"
    assert control.fault_reason(200, 50.0, 40, ctl) == "UNDERVOLTAGE"
    assert control.fault_reason(235, 52.0, 40, ctl) == "OVERFREQUENCY"
    assert control.fault_reason(235, 50.0, 90, ctl) == "OVERTEMP"


def test_safety_clamp_rejects_dangerous_setpoints(monkeypatch):
    s = SunSpecStore()
    s.set_scaled("Set_VMax", 400)  # absurd over-voltage trip (disables protection)
    s.set_scaled("Set_WMax", 99000)  # far beyond nameplate

    # Clamp OFF (the insecure default): the PLC trusts the attacker's values.
    monkeypatch.setattr(config, "SAFETY_CLAMP", False)
    ctl = control.resolve(s)
    assert ctl.vmax == pytest.approx(400)
    assert ctl.clamped is False

    # Clamp ON: values are forced back into the safe envelope.
    monkeypatch.setattr(config, "SAFETY_CLAMP", True)
    ctl = control.resolve(s)
    assert ctl.vmax <= control.SAFE_VMAX_V
    assert ctl.max_power_w <= control.SAFE_WMAX_W
    assert ctl.clamped is True
