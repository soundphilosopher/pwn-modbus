"""Control and safety policy for the UPS.

Resolves the writable registers into the effective behaviour the simulation obeys. As with
the other devices, :data:`~pwn_modbus.config.SAFETY_CLAMP` (default **off**) is the
security lesson: without it the UPS lets its charger and its audible alarm be switched off
(so the battery drains silently); with it on, the charger and the alarm are forced back on
— but the protocol is still unauthenticated either way, so the output relay can still be
opened and the load cut.
"""

from __future__ import annotations

from dataclasses import dataclass

from .. import config
from ..sunspec.store import RegisterStore


@dataclass
class EffectiveControls:
    output_ena: bool
    alarm_ena: bool
    charger_ena: bool
    self_test: bool
    low_batt_thr: int
    clamped: bool


def resolve(store: RegisterStore) -> EffectiveControls:
    output_ena = store.get_point("Output_Ena") == 1
    alarm_ena = store.get_point("Alarm_Ena") == 1
    charger_ena = store.get_point("Charger_Ena") == 1
    self_test = store.get_point("SelfTest") == 1
    low_batt_thr = store.get_point("LowBatt_Thr")

    clamped = False
    if config.SAFETY_CLAMP:
        if not charger_ena:
            charger_ena, clamped = True, True
        if not alarm_ena:
            alarm_ena, clamped = True, True

    return EffectiveControls(output_ena, alarm_ena, charger_ena, self_test, low_batt_thr, clamped)
