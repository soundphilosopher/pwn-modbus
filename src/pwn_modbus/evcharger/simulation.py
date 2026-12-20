"""Simulation for the EV charger (EVSE).

A car is assumed plugged in. The box offers a charging current (bounded by the cable
rating and, when DLM is on, the supply budget); the car draws up to that and up to its own
onboard-charger limit. Power follows from current, voltage and the number of phases, and the
session slowly fills the battery.

The abuse cases the lab demonstrates:

* **Overload** — raise the current limit past the supply budget and switch DLM off. The box
  draws more than the connection can carry (``OVERLOAD`` / ``DLM_DEFEATED``); if it persists,
  the upstream breaker trips (``BREAKER_TRIP`` → ``FAULT``) and charging stops dead.
* **Throttle** — pin the limit to the 6 A minimum so the car charges at a trickle.
* **Stop** — clear the enable so the car never charges.
"""

from __future__ import annotations

from .. import config
from ..sunspec.store import RegisterStore
from . import control
from . import registers as reg

TRIP_DWELL_S = 4.0  # seconds over budget before the upstream breaker trips
OVERTEMP_C = 60.0
PF = 1.0  # EV charging is essentially unity power factor


class Simulation:
    def __init__(self, store: RegisterStore, *, seed: int | None = None) -> None:
        self.store = store
        self.elapsed = 0.0
        self.soc = config.EVSE_START_SOC
        self.temp = 20.0
        self.session_wh = 0.0
        self.total_wh = 0.0
        self.tripped = False
        self._over_s = 0.0

    def tick(self, dt: float | None = None) -> None:
        dt = config.SIM_TICK_S if dt is None else dt
        self.elapsed += dt

        ctl = control.resolve(self.store)
        budget = config.EVSE_SUPPLY_A

        # What the car would draw if nothing tripped: the offered current, capped by the
        # car's onboard charger, and only while enabled with room left in the battery.
        want = min(ctl.offered_a, config.EVSE_CAR_MAX_A)
        if not ctl.enabled or self.soc >= 100.0:
            want = 0.0

        # Breaker logic: sustained draw over the supply budget trips it; the trip clears
        # once the *commanded* draw is back within budget (i.e. the attack is undone).
        if want > budget + 0.05:
            self._over_s += dt
            if self._over_s >= TRIP_DWELL_S:
                self.tripped = True
        else:
            self._over_s = 0.0
            if self.tripped:
                self.tripped = False

        current = 0.0 if self.tripped else want
        charging = current > 0.1
        power = current * ctl.phases * config.EVSE_VOLTAGE * PF

        # Energy + state of charge.
        wh = power * dt / 3600.0
        self.session_wh += wh
        self.total_wh += wh
        if config.EVSE_BATTERY_WH > 0:
            self.soc = min(100.0, self.soc + wh / config.EVSE_BATTERY_WH * 100.0)

        # Connector thermal model: warms with the square of the current fraction.
        frac = current / max(ctl.hw_max_a, 1.0)
        self.temp += (20.0 + frac * frac * 50.0 - self.temp) * 0.05 * dt

        # Flags.
        evt = 0
        if current > budget + 0.05:
            evt |= reg.EVT_OVERLOAD
            if not ctl.dlm:
                evt |= reg.EVT_DLM_DEFEATED
        if self.temp > OVERTEMP_C:
            evt |= reg.EVT_OVERTEMP
        if self.tripped:
            evt |= reg.EVT_BREAKER_TRIP

        # State.
        if self.tripped:
            state = reg.ES_FAULT
        elif charging:
            state = reg.ES_CHARGING
        elif not ctl.enabled:
            state = reg.ES_SUSPENDED
        else:
            state = reg.ES_CONNECTED

        self._write(current, power, ctl.phases, state, evt)

    def _write(self, current, power, phases, state, evt) -> None:
        s = self.store
        s.set_point("V_ac", int(config.EVSE_VOLTAGE))
        s.set_scaled("Current", current)
        s.set_point("Power", int(power))
        s.set_point("Phases", phases)
        s.set_point("Energy_Wh", int(self.session_wh))
        s.set_point("Energy_Total", int(self.total_wh))
        s.set_point("SoC", round(self.soc))
        s.set_scaled("Temp", self.temp)
        s.set_point("State", state)
        s.set_point("Evt", evt)
