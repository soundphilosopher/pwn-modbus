"""Simulation for the grid-connection energy meter.

Models the net power at the house's grid connection: a base household load minus a PV
generation curve over the compressed "solar day". Net power is positive when importing
from the grid and negative when exporting. Everything the meter reports is multiplied by
the writable **CT ratio**, so corrupting that register falsifies every reading from then
on — which is exactly what the ``meter-spoof`` attack does.

This is an independent grid-tie meter model; it is not wired to the other PLCs' instant
values (real meters, inverters and energy managers never agree to the watt either). The
gateway cross-checks it against the inverter and flags gross divergence.
"""

from __future__ import annotations

import math
import random

from .. import config
from ..sunspec.store import RegisterStore
from . import registers as reg


class Simulation:
    def __init__(self, store: RegisterStore, *, seed: int | None = None) -> None:
        self.store = store
        self.rng = random.Random(seed)
        self.elapsed = 0.0
        self.e_import = 0.0  # Wh
        self.e_export = 0.0  # Wh

    def _pv(self) -> float:
        phase = (self.elapsed % config.SIM_DAY_S) / config.SIM_DAY_S
        elevation = math.sin(2 * math.pi * (phase - 0.25))
        return config.SIM_PV_PEAK_W * max(0.0, elevation)

    def tick(self, dt: float | None = None) -> None:
        dt = config.SIM_TICK_S if dt is None else dt
        self.elapsed += dt

        base_load = config.METER_BASE_LOAD_W + self.rng.gauss(0.0, 60.0)
        true_net = base_load - self._pv()  # + import, - export

        ct = self.store.get_scaled("CT_Ratio")  # calibration multiplier (1.0 nominal)
        offset = self.store.get_scaled("P_Offset")  # calibration bias in W (0 nominal)
        reported = true_net * ct + offset

        # Energy accumulators integrate the reported (possibly falsified) power.
        self.e_import += max(0.0, reported) * dt / 3600.0
        self.e_export += max(0.0, -reported) * dt / 3600.0

        evt = 0
        if reported < 0:
            evt |= reg.EVT_REVERSE_POWER
        if abs(ct - 1.0) > 0.05 or abs(offset) > 1.0:
            evt |= reg.EVT_MISCALIBRATED

        self._write(reported, ct, evt)

    def _write(self, reported: float, ct: float, evt: int) -> None:
        s = self.store
        for ph in ("V_L1", "V_L2", "V_L3"):
            s.set_scaled(ph, 230.0 + self.rng.gauss(0.0, 0.4))
        s.set_scaled("Freq", 50.0 + self.rng.gauss(0.0, 0.02))
        s.set_scaled("P_total", reported)
        s.set_scaled("PF", 0.98)
        s.set_point("E_import", int(self.e_import))
        s.set_point("E_export", int(self.e_export))
        s.set_point("Evt", evt)
