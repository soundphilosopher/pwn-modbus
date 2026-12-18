"""Simulation for the UPS.

Models the battery state of charge as a balance between charging (on mains) and
discharging (on battery), the load it carries, and the runtime that charge buys. Mains are
healthy by default, so the UPS sits ONLINE with a full battery. The attacker's levers act
straight off the writable registers:

* opening the output relay (``Output_Ena`` = 0) cuts the protected load immediately;
* holding a battery self-test (``SelfTest`` = 1) keeps the UPS on battery so it discharges;
* disabling the charger (``Charger_Ena`` = 0) stops it ever refilling.

Combine the last two and the battery quietly empties — so the next real outage drops the
load with no warning, especially if the alarm has also been silenced.
"""

from __future__ import annotations

import random

from .. import config
from ..sunspec.store import RegisterStore
from . import control
from . import registers as reg

NOMINAL_V = 230
NOMINAL_HZ = 50.0
BATT_FULL_V = 27.3  # a 24 V (2x12 V) string, float-charged
BATT_EMPTY_V = 21.0


class Simulation:
    def __init__(self, store: RegisterStore, *, seed: int | None = None) -> None:
        self.store = store
        self.rng = random.Random(seed)
        self.elapsed = 0.0
        self.charge = 100.0  # battery state of charge, %
        self.batt_temp = 25.0

    def _load_pct(self) -> float:
        # Steady protected load (network gear, NVR, heating controls) with small jitter.
        return max(0.0, config.UPS_LOAD_MEAN_PCT + self.rng.gauss(0.0, 1.5))

    def tick(self, dt: float | None = None) -> None:
        dt = config.SIM_TICK_S if dt is None else dt
        self.elapsed += dt

        ctl = control.resolve(self.store)
        load_pct = self._load_pct()
        load_w = config.UPS_RATED_W * load_pct / 100.0

        # Operating status ----------------------------------------------------
        on_battery = ctl.self_test  # mains are healthy; only a self-test runs on battery
        output_live = ctl.output_ena

        if not output_live:
            status = reg.US_OUTPUT_OFF
        elif on_battery:
            status = reg.US_ON_BATTERY
        else:
            status = reg.US_ONLINE

        # Battery charge balance ---------------------------------------------
        capacity_wh = config.UPS_BATTERY_WH
        if on_battery and output_live:
            # discharge at the load
            self.charge -= (load_w * dt / 3600.0) / capacity_wh * 100.0
        elif ctl.charger_ena:
            # recharge toward full
            self.charge += (config.UPS_CHARGE_W * dt / 3600.0) / capacity_wh * 100.0
        self.charge = max(0.0, min(100.0, self.charge))

        # Runtime estimate (minutes the current load lasts on the battery) ----
        remaining_wh = capacity_wh * self.charge / 100.0
        runtime_min = int(remaining_wh / load_w * 60.0) if load_w > 1.0 else 999

        # Battery voltage sags with charge; temperature rises while discharging
        batt_v = BATT_EMPTY_V + (BATT_FULL_V - BATT_EMPTY_V) * self.charge / 100.0
        temp_target = 25.0 + (18.0 if on_battery and output_live else 0.0)
        self.batt_temp += (temp_target - self.batt_temp) * 0.02 * dt

        input_v = NOMINAL_V + int(self.rng.gauss(0.0, 1.5))
        output_v = NOMINAL_V + int(self.rng.gauss(0.0, 1.0)) if output_live else 0

        # Flags ---------------------------------------------------------------
        evt = 0
        if on_battery and output_live:
            evt |= reg.EVT_ON_BATTERY
        if self.charge < ctl.low_batt_thr:
            evt |= reg.EVT_LOW_BATTERY
        if load_pct > 100.0:
            evt |= reg.EVT_OVERLOAD
        if not ctl.charger_ena:
            evt |= reg.EVT_CHARGER_OFF
        if not output_live:
            evt |= reg.EVT_OUTPUT_OFF
        if self.batt_temp > 40.0:
            evt |= reg.EVT_OVERTEMP
        # A silenced alarm hides the whole lot from anyone standing next to it — the
        # flags still read out over Modbus, which is how the HMI (and the attacker) see it.

        self._write(input_v, output_v, load_pct, batt_v, runtime_min, status, evt)

    def _write(self, input_v, output_v, load_pct, batt_v, runtime_min, status, evt) -> None:
        s = self.store
        s.set_point("InputV", input_v)
        s.set_point("OutputV", output_v)
        s.set_scaled("Freq", NOMINAL_HZ)
        s.set_point("Load", int(load_pct))
        s.set_point("BattCharge", int(self.charge))
        s.set_scaled("BattV", batt_v)
        s.set_point("Runtime", min(runtime_min, 0xFFFF))
        s.set_scaled("BattTemp", self.batt_temp)
        s.set_point("Status", status)
        s.set_point("Evt", evt)
