"""Physics simulation for the solar inverter.

A light but plausible model, stepped once per tick, that writes engineering values
into the SunSpec register store:

* a bell-curve solar irradiance over a compressed "day" -> available DC power,
* inverter conversion to AC, subject to the resolved control limits,
* a fluctuating household load, and the exported (saved) surplus,
* grid voltage / frequency with mild variation,
* cabinet temperature that rises with load (and runs away on overload),
* lifetime energy accumulation,
* the SunSpec operating-state (``St``) register.

The point of keeping real control semantics (Conn, power limit, trip points) is that
an attacker's Modbus writes produce visibly correct physical consequences on the HMI.
"""

from __future__ import annotations

import math
import random

from .. import config
from ..sunspec import registers as reg
from ..sunspec.store import SunSpecStore
from . import control

NOMINAL_V = 230.0
NOMINAL_HZ = 50.0
INVERTER_EFF = 0.97


class Simulation:
    def __init__(self, store: SunSpecStore, *, seed: int | None = None) -> None:
        self.store = store
        self.rng = random.Random(seed)
        self.elapsed = 0.0  # simulated seconds since start
        self.temp = control.AMBIENT_C
        self.energy_wh = 0.0  # float accumulator (register is integer Wh)
        self.last_fault: str | None = None

        # Latest derived values (handy for tests / logging).
        self.pv_dc_w = 0.0
        self.ac_w = 0.0
        self.load_w = 0.0
        self.exported_w = 0.0
        self.voltage = NOMINAL_V
        self.freq = NOMINAL_HZ
        self.state = reg.ST_OFF

    # --- environment models ---------------------------------------------------

    def _irradiance(self) -> float:
        """0..1 solar intensity over the compressed day (half-sine arc)."""
        phase = (self.elapsed % config.SIM_DAY_S) / config.SIM_DAY_S
        base = max(0.0, math.sin(math.pi * phase))
        clouds = 1.0 - 0.25 * max(0.0, self.rng.gauss(0.0, 0.3))
        return max(0.0, base * clouds)

    def _household_load(self) -> float:
        phase = (self.elapsed % config.SIM_DAY_S) / config.SIM_DAY_S
        # Morning and evening bumps on top of a base load.
        shape = 0.5 + 0.5 * math.sin(2 * math.pi * (phase - 0.15))
        load = 500.0 + 2000.0 * shape + self.rng.gauss(0.0, 120.0)
        return max(150.0, load)

    def _grid_voltage(self) -> float:
        drift = 6.0 * math.sin(2 * math.pi * (self.elapsed / (config.SIM_DAY_S / 3)))
        return NOMINAL_V + drift + self.rng.gauss(0.0, 0.8)

    # --- step -----------------------------------------------------------------

    def tick(self, dt: float | None = None) -> None:
        dt = config.SIM_TICK_S if dt is None else dt
        self.elapsed += dt

        ctl = control.resolve(self.store)
        irr = self._irradiance()
        self.pv_dc_w = irr * config.SIM_PV_PEAK_W
        self.load_w = self._household_load()
        self.voltage = self._grid_voltage()
        self.freq = NOMINAL_HZ + self.rng.gauss(0.0, 0.02)

        producible = self.pv_dc_w * INVERTER_EFF

        # Decide operating state.
        fault = control.fault_reason(self.voltage, self.freq, self.temp, ctl)
        if not ctl.connected:
            self.state, self.ac_w = reg.ST_OFF, 0.0
        elif fault is not None:
            self.state, self.ac_w = reg.ST_FAULT, 0.0
        elif self.pv_dc_w < 0.01 * config.SIM_PV_PEAK_W:
            self.state, self.ac_w = reg.ST_SLEEPING, 0.0
        else:
            capped = min(producible, ctl.max_power_w)
            self.ac_w = max(0.0, capped)
            self.state = reg.ST_THROTTLED if capped < producible - 1 else reg.ST_MPPT

        self.last_fault = fault

        # Cabinet temperature: relaxes toward a load-driven target. Overload
        # (output beyond nameplate because a safety limit was removed) drives it
        # into the fault region.
        overload = self.ac_w / config.SIM_PV_PEAK_W
        target = control.AMBIENT_C + 45.0 * overload + (25.0 * max(0.0, overload - 1.0))
        self.temp += (target - self.temp) * min(1.0, dt / 20.0)

        self.exported_w = max(0.0, self.ac_w - self.load_w)

        self._write_registers(dt)

    # --- register projection --------------------------------------------------

    def _write_registers(self, dt: float) -> None:
        s = self.store
        dcv = 600.0 if self.pv_dc_w > 1 else 0.0
        dca = self.pv_dc_w / dcv if dcv else 0.0
        current = self.ac_w / (self.voltage * math.sqrt(3)) if self.ac_w else 0.0

        s.set_scaled("I_W", self.ac_w)
        s.set_scaled("I_DCW", self.pv_dc_w)
        s.set_scaled("I_DCV", dcv)
        s.set_scaled("I_DCA", dca)
        s.set_scaled("I_A", current * 3)
        s.set_scaled("I_AphA", current)
        s.set_scaled("I_AphB", current)
        s.set_scaled("I_AphC", current)
        for p in ("I_PhVphA", "I_PhVphB", "I_PhVphC"):
            s.set_scaled(p, self.voltage)
        for p in ("I_PPVphAB", "I_PPVphBC", "I_PPVphCA"):
            s.set_scaled(p, self.voltage * math.sqrt(3))
        s.set_scaled("I_Hz", self.freq)
        s.set_scaled("I_VA", self.ac_w)
        s.set_scaled("I_PF", 100.0 if self.ac_w else 0.0)
        s.set_scaled("I_TmpCab", self.temp)
        s.set_scaled("I_TmpSnk", self.temp - 3)
        s.set_point("I_St", self.state)

        # Site meter block: household load and exported surplus.
        s.set_scaled("Me_W", self.load_w)
        s.set_scaled("Me_Exported", self.exported_w)

        # Lifetime energy accumulator (Wh).
        self.energy_wh += self.ac_w * dt / 3600.0
        s.set_point("I_WH", int(self.energy_wh))
