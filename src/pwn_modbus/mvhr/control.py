"""Control and safety policy for the MVHR unit.

Resolves the writable registers into the effective behaviour the simulation obeys. As with
the other devices, :data:`~pwn_modbus.config.SAFETY_CLAMP` (default **off**) is the
security lesson: without it the unit trusts any fan level and lets frost protection be
switched off; with it on, the fan level is clamped to a sane range and frost protection is
forced back on — but the protocol is still unauthenticated either way.
"""

from __future__ import annotations

from dataclasses import dataclass

from .. import config
from ..sunspec.store import RegisterStore

MAX_FAN_PCT = 100


@dataclass
class EffectiveControls:
    on: bool
    mode: int
    fan_level: int  # requested %, before CO2 demand boost
    set_co2: int
    bypass_ena: bool
    frost_ena: bool
    frost_thr: float
    clamped: bool


def resolve(store: RegisterStore) -> EffectiveControls:
    on = store.get_point("OnOff") == 1
    mode = store.get_point("Mode")
    fan_level = store.get_point("FanLevel")
    set_co2 = store.get_point("Set_CO2")
    bypass_ena = store.get_point("Bypass_Ena") == 1
    frost_ena = store.get_point("Frost_Ena") == 1
    frost_thr = store.get_scaled("Frost_Thr")

    clamped = False
    if config.SAFETY_CLAMP:
        if fan_level > MAX_FAN_PCT:
            fan_level, clamped = MAX_FAN_PCT, True
        if not frost_ena:
            frost_ena, clamped = True, True

    return EffectiveControls(
        on, mode, fan_level, set_co2, bypass_ena, frost_ena, frost_thr, clamped
    )
