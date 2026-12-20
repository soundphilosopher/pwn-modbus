"""Control and safety policy for the EV charger (EVSE).

Resolves the writable registers into the current the box will actually offer the car.
Two limits bound it: the **cable/connector rating** (a hard physical ceiling) and, when
**dynamic load management (DLM)** is on, the **supply current budget** — the headroom the
house connection has for the car after its other loads. DLM is the feature that keeps the
car's draw under the main fuse.

As with the other devices, :data:`~pwn_modbus.config.SAFETY_CLAMP` (default **off**) is the
lesson: without it the box honours any current limit and lets DLM be switched off; with it
on, DLM is forced back on and the offered current is clamped to the supply budget and the
cable rating.
"""

from __future__ import annotations

from dataclasses import dataclass

from .. import config


@dataclass
class EffectiveControls:
    enabled: bool
    offered_a: float  # current actually offered to the car, after every limit
    commanded_a: float  # the raw current-limit setpoint (before clamping)
    hw_max_a: float
    supply_budget_a: float
    phases: int
    dlm: bool
    clamped: bool


def resolve(store) -> EffectiveControls:
    enabled = store.get_point("ChargeEnable") == 1
    commanded = store.get_scaled("Cur_Set")
    hw_max = store.get_scaled("Cur_HwMax")
    phases = store.get_point("PhaseMode") or 3
    dlm = store.get_point("DLM_Ena") == 1
    budget = config.EVSE_SUPPLY_A

    offered = commanded
    offered = min(offered, hw_max)  # the cable is a hard physical ceiling
    if dlm:
        offered = min(offered, budget)  # DLM keeps the car under the main fuse

    clamped = False
    if config.SAFETY_CLAMP:
        dlm = True
        safe = min(commanded, hw_max, budget)
        if safe != offered or store.get_point("DLM_Ena") != 1:
            clamped = True
        offered = safe

    offered = max(0.0, offered)
    return EffectiveControls(
        enabled, offered, commanded, hw_max, budget, phases, dlm, clamped
    )
