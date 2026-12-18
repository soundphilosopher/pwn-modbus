"""Simulation for the MVHR ventilation unit.

Tracks indoor CO2 as a balance between occupant generation and ventilation removal, and
the air temperatures across the heat exchanger. Turning the fans off (or down) lets CO2
climb; disabling frost protection in the cold ices the exchanger and collapses heat
recovery. Both are driven straight off the writable registers an attacker can reach.
"""

from __future__ import annotations

import math
import random

from .. import config
from ..sunspec.store import RegisterStore
from . import control
from . import registers as reg

OUTDOOR_CO2 = 420.0  # ppm of fresh outdoor air
INDOOR_C = 21.0  # extract (indoor) air temperature
RECOV_NOMINAL = 0.85  # heat-recovery efficiency when healthy
RECOV_ICED = 0.30  # efficiency once the exchanger ices up
FAN_RPM_MAX = 3500


class Simulation:
    def __init__(self, store: RegisterStore, *, seed: int | None = None) -> None:
        self.store = store
        self.rng = random.Random(seed)
        self.elapsed = 0.0
        self.co2 = 650.0
        self.filter_remain = 100.0

    def _outdoor(self) -> float:
        phase = (self.elapsed % config.SIM_DAY_S) / config.SIM_DAY_S
        swing = config.SIM_OUTDOOR_SWING_C * math.sin(2 * math.pi * (phase - 0.25))
        return config.SIM_OUTDOOR_MEAN_C + swing + self.rng.gauss(0.0, 0.1)

    def _effective_level(self, ctl: control.EffectiveControls) -> int:
        if not ctl.on:
            return 0
        if ctl.mode == reg.VM_BOOST:
            return 100
        if ctl.mode == reg.VM_AWAY:
            return min(ctl.fan_level, 20)
        if ctl.mode == reg.VM_AUTO:
            return 100 if self.co2 > ctl.set_co2 else max(ctl.fan_level, 20)
        return ctl.fan_level  # MANUAL

    def tick(self, dt: float | None = None) -> None:
        dt = config.SIM_TICK_S if dt is None else dt
        self.elapsed += dt

        ctl = control.resolve(self.store)
        outdoor = self._outdoor()
        level = self._effective_level(ctl)

        # CO2 balance: constant occupant generation vs ventilation proportional to airflow.
        gen = config.MVHR_CO2_GEN_PPM_S
        vent = (level / 100.0) * config.MVHR_VENT_K
        self.co2 += gen * dt - vent * (self.co2 - OUTDOOR_CO2) * dt
        self.co2 = max(OUTDOOR_CO2, self.co2)

        # Heat exchanger: summer bypass opens when it's warm outside; a cold intake with
        # frost protection off ices the core and collapses recovery.
        iced = (not ctl.frost_ena) and outdoor < ctl.frost_thr
        bypass = ctl.bypass_ena and outdoor > INDOOR_C
        if bypass:
            recov = 0.0
        elif iced:
            recov = RECOV_ICED
        else:
            recov = RECOV_NOMINAL
        supply = outdoor + recov * (INDOOR_C - outdoor) if level > 0 else INDOOR_C
        exhaust = INDOOR_C - recov * (INDOOR_C - outdoor)

        if level > 0:
            self.filter_remain = max(0.0, self.filter_remain - 0.001 * dt)

        evt = 0
        if self.co2 > 1500:
            evt |= reg.EVT_CO2_HIGH
        if iced:
            evt |= reg.EVT_FROST_RISK
        if self.filter_remain <= 0:
            evt |= reg.EVT_FILTER_BLOCKED
        if level > control.MAX_FAN_PCT:
            evt |= reg.EVT_FAN_OVERSPEED

        self._write(ctl, level, outdoor, supply, exhaust, recov, bypass, evt)

    def _write(self, ctl, level, outdoor, supply, exhaust, recov, bypass, evt) -> None:
        s = self.store
        s.set_scaled("T_outdoor", outdoor)
        s.set_scaled("T_supply", supply)
        s.set_scaled("T_extract", INDOOR_C)
        s.set_scaled("T_exhaust", exhaust)
        s.set_point("CO2", int(self.co2))
        s.set_point("RH", int(42 + self.rng.gauss(0.0, 1.0)))
        rpm = int((level / 100.0) * FAN_RPM_MAX)
        s.set_point("FanSupply", rpm)
        s.set_point("FanExtract", rpm)
        s.set_point("HeatRecov", int(recov * 100))
        s.set_point("P_elec", int((level / 100.0) ** 2 * config.MVHR_FAN_MAX_W))
        s.set_point("BypassActive", 1 if bypass else 0)
        s.set_point("FilterRemain", int(self.filter_remain))
        s.set_point("Evt", evt)
