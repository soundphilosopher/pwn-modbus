"""Control and safety policy for the inverter.

Clients write control/settings registers over Modbus (model 123 + the vendor
settings block). This module reads those registers back and resolves them into the
*effective* limits the physics simulation obeys, and decides when a protection trip
fires.

The security lesson lives in :data:`SAFETY_CLAMP`. By default it is **off**: the PLC
trusts whatever a client wrote, so an attacker who can reach Modbus can push a
physically dangerous or plant-stopping configuration and it simply takes effect. Turn
it on (``SAFETY_CLAMP=1``) to see a defensively-designed PLC reject out-of-range
setpoints — but note that even then, confidentiality and availability are already
lost, because Modbus itself still has no authentication.
"""

from __future__ import annotations

from dataclasses import dataclass

from .. import config
from ..sunspec.store import SunSpecStore

# Physical/plant envelope the real hardware can tolerate.
NAMEPLATE_W = config.SIM_PV_PEAK_W
SAFE_WMAX_W = NAMEPLATE_W * 1.1
SAFE_VMAX_V = 264.0  # ~ +15% of 230 V nominal
SAFE_VMIN_V = 195.0  # ~ -15%
SAFE_HZMAX_HZ = 51.5

AMBIENT_C = 25.0
TEMP_FAULT_C = 85.0  # cabinet temperature that represents hardware damage / trip


@dataclass
class EffectiveControls:
    connected: bool
    max_power_w: float
    vmax: float
    vmin: float
    hzmax: float
    clamped: bool  # True if SAFETY_CLAMP overrode a written value


def resolve(store: SunSpecStore) -> EffectiveControls:
    connected = store.get_point("Ctl_Conn") == 1

    # Power limit: model 123 WMaxLimPct (only when enabled) and the settings WMax cap.
    limit_pct = (
        store.get_scaled("Ctl_WMaxLimPct") if store.get_point("Ctl_WMaxLim_Ena") == 1 else 100.0
    )
    limit_pct = max(0.0, min(limit_pct, 100.0))
    wmax = store.get_scaled("Set_WMax")
    max_power = min(NAMEPLATE_W * limit_pct / 100.0, wmax)

    vmax = store.get_scaled("Set_VMax")
    vmin = store.get_scaled("Set_VMin")
    hzmax = store.get_scaled("Set_HzMax")

    clamped = False
    if config.SAFETY_CLAMP:
        if wmax > SAFE_WMAX_W:
            max_power = min(max_power, NAMEPLATE_W * limit_pct / 100.0, SAFE_WMAX_W)
            clamped = True
        if vmax > SAFE_VMAX_V:
            vmax, clamped = SAFE_VMAX_V, True
        if vmin < SAFE_VMIN_V:
            vmin, clamped = SAFE_VMIN_V, True
        if hzmax > SAFE_HZMAX_HZ:
            hzmax, clamped = SAFE_HZMAX_HZ, True

    return EffectiveControls(connected, max_power, vmax, vmin, hzmax, clamped)


def fault_reason(voltage: float, freq: float, temp: float, ctl: EffectiveControls) -> str | None:
    """Return a protection-trip reason, or None if the inverter may run."""
    if temp >= TEMP_FAULT_C:
        return "OVERTEMP"
    if voltage >= ctl.vmax:
        return "OVERVOLTAGE"
    if voltage <= ctl.vmin:
        return "UNDERVOLTAGE"
    if freq >= ctl.hzmax:
        return "OVERFREQUENCY"
    return None
