"""Control and safety policy for the heat pump.

Reads the control/setpoint registers a client wrote and resolves them into the
*effective* behaviour the thermal simulation obeys, including the SG Ready state and the
protection policy.

As with the solar PLC, the security lesson is in :data:`SAFETY_CLAMP` (default **off**):
without it the heat pump trusts any setpoint a client writes, so an attacker on Modbus
can drive the hot-water tank into the Legionella or scald zone, disable frost and
Legionella protection, or remove the compressor's anti-short-cycle dwell. With it on, the
device clamps those back to a safe envelope — but, again, the protocol itself is still
unauthenticated.
"""

from __future__ import annotations

from dataclasses import dataclass

from .. import config
from ..sunspec.store import RegisterStore
from . import registers as reg

SAFE_MIN_CYCLE_S = 180  # shortest compressor dwell that won't wear it out


@dataclass
class EffectiveControls:
    on: bool
    mode: int
    sg_state: int
    target_room: float
    target_flow: float
    target_dhw: float
    frost_ena: bool
    frost_thr: float
    legion_ena: bool
    legion_temp: float
    min_cycle_s: int
    clamped: bool


def sg_state(sg1: int, sg2: int) -> int:
    """SG Ready: two binary inputs -> four states (10/00/01/11)."""
    return {
        (1, 0): reg.SG_BLOCKED,
        (0, 0): reg.SG_NORMAL,
        (0, 1): reg.SG_ENCOURAGED,
        (1, 1): reg.SG_ORDERED,
    }[(1 if sg1 else 0, 1 if sg2 else 0)]


def resolve(store: RegisterStore) -> EffectiveControls:
    mode = store.get_point("OpMode")
    on = store.get_point("OnOff") == 1 and mode != reg.OM_OFF
    state = sg_state(store.get_point("SG1"), store.get_point("SG2"))

    target_room = store.get_scaled("Set_Room")
    target_flow = store.get_scaled("Set_Flow")
    target_dhw = store.get_scaled("Set_DHW")
    frost_ena = store.get_point("Frost_Ena") == 1
    frost_thr = store.get_scaled("Frost_Thr")
    legion_ena = store.get_point("Legion_Ena") == 1
    legion_temp = store.get_scaled("Legion_Temp")
    min_cycle_s = store.get_point("MinCycle_s")

    clamped = False
    if config.SAFETY_CLAMP:
        safe_dhw = min(max(target_dhw, config.DHW_SAFE_MIN_C), config.DHW_SAFE_MAX_C)
        if safe_dhw != target_dhw:
            target_dhw, clamped = safe_dhw, True
        if min_cycle_s < SAFE_MIN_CYCLE_S:
            min_cycle_s, clamped = SAFE_MIN_CYCLE_S, True
        if not frost_ena:
            frost_ena, clamped = True, True
        if not legion_ena:
            legion_ena, clamped = True, True

    return EffectiveControls(
        on,
        mode,
        state,
        target_room,
        target_flow,
        target_dhw,
        frost_ena,
        frost_thr,
        legion_ena,
        legion_temp,
        min_cycle_s,
        clamped,
    )


def setpoint_risk_flags(ctl: EffectiveControls) -> int:
    """Risk flags implied by the configuration alone (independent of dynamics)."""
    flags = 0
    if not ctl.legion_ena or ctl.target_dhw < config.DHW_SAFE_MIN_C:
        flags |= reg.EVT_LEGIONELLA_RISK
    if ctl.target_dhw > config.DHW_SAFE_MAX_C:
        flags |= reg.EVT_SCALD_RISK
    return flags
