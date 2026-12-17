"""Thermal simulation for the air-to-water heat pump.

A light but plausible model, stepped once per tick:

* outdoor temperature follows a seasonal mean plus a daily swing (default winter, so
  there is real heating demand);
* the building's room temperature leaks toward outdoor and is pushed toward its setpoint
  while the compressor heats it;
* the hot-water tank cools slowly and is reheated on demand, on a periodic Legionella
  disinfection cycle, or when SG Ready asks for a PV boost;
* COP falls as the gap between the sink temperature and outdoor widens;
* the compressor honours a minimum on/off dwell (anti-short-cycle) unless an attacker
  removes it;
* protection logic (frost, Legionella, scald) raises the fault/risk flags.

An attacker's Modbus writes therefore produce visible physical consequences.
"""

from __future__ import annotations

import math
import random

from .. import config
from ..sunspec.store import RegisterStore
from . import control
from . import registers as reg

LEGION_PERIOD_S = 240.0  # run a disinfection cycle this often (compressed time)
LEGION_WINDOW_S = 30.0  # for this long
SHORT_CYCLE_WINDOW_S = 60.0
SHORT_CYCLE_LIMIT = 6  # transitions within the window -> short-cycling


class Simulation:
    def __init__(self, store: RegisterStore, *, seed: int | None = None) -> None:
        self.store = store
        self.rng = random.Random(seed)
        self.elapsed = 0.0

        self.room = 20.5
        self.dhw = 50.0
        self.outdoor = config.SIM_OUTDOOR_MEAN_C
        self.flow = 25.0
        self.compressor_on = False
        self.servicing = "idle"
        self.time_in_state = 1e6  # allow an immediate first switch
        self._transitions: list[float] = []

    def _outdoor(self) -> float:
        phase = (self.elapsed % config.SIM_DAY_S) / config.SIM_DAY_S
        swing = config.SIM_OUTDOOR_SWING_C * math.sin(2 * math.pi * (phase - 0.25))
        return config.SIM_OUTDOOR_MEAN_C + swing + self.rng.gauss(0.0, 0.1)

    def _legionella_active(self, legion_ena: bool) -> bool:
        return legion_ena and (self.elapsed % LEGION_PERIOD_S) < LEGION_WINDOW_S

    def tick(self, dt: float | None = None) -> None:
        dt = config.SIM_TICK_S if dt is None else dt
        self.elapsed += dt
        self.time_in_state += dt

        ctl = control.resolve(self.store)
        self.outdoor = self._outdoor()

        # Desired behaviour --------------------------------------------------
        frost_override = ctl.frost_ena and (
            self.room <= ctl.frost_thr or self.flow <= ctl.frost_thr
        )
        legion = self._legionella_active(ctl.legion_ena)

        eff_dhw_target = ctl.target_dhw
        if ctl.sg_state == reg.SG_ENCOURAGED:  # PV boost: soak surplus into the tank
            eff_dhw_target = min(65.0, ctl.target_dhw + 10.0)
        if legion:
            eff_dhw_target = max(eff_dhw_target, ctl.legion_temp)

        heat_mode = ctl.mode in (reg.OM_AUTO, reg.OM_HEAT)
        dhw_mode = ctl.mode in (reg.OM_AUTO, reg.OM_DHW)
        dhw_demand = dhw_mode and self.dhw < eff_dhw_target - 1.0
        heat_demand = heat_mode and self.room < ctl.target_room - 0.3

        blocked = ctl.sg_state == reg.SG_BLOCKED and not frost_override
        ordered = ctl.sg_state == reg.SG_ORDERED

        if (not ctl.on and not frost_override) or blocked:
            desired_on, servicing = False, "idle"
        elif ordered:  # forced max run: top up the tank, else heat the house
            desired_on = True
            servicing = "dhw" if self.dhw < eff_dhw_target else "room"
        elif dhw_demand or legion:
            desired_on, servicing = True, "dhw"  # DHW has priority
        elif heat_demand or frost_override:
            desired_on, servicing = True, "room"
        else:
            desired_on, servicing = False, "idle"

        # Compressor state machine with anti-short-cycle dwell ---------------
        if desired_on != self.compressor_on and self.time_in_state >= ctl.min_cycle_s:
            self.compressor_on = desired_on
            self.time_in_state = 0.0
            self._transitions.append(self.elapsed)
        if self.compressor_on:
            self.servicing = servicing if servicing != "idle" else self.servicing

        # Thermal transfer ---------------------------------------------------
        sink = eff_dhw_target if self.servicing == "dhw" else ctl.target_flow
        cop = max(1.5, 5.0 - 0.08 * (sink - self.outdoor))
        speed = 1.0 if (ordered or self.servicing == "dhw") else 0.85
        thermal = config.HP_THERMAL_MAX_W * speed if self.compressor_on else 0.0
        elec = thermal / cop if self.compressor_on else 20.0  # standby draw

        if self.compressor_on and self.servicing == "dhw":
            self.dhw += (thermal / config.HP_THERMAL_MAX_W) * 0.09 * dt
            self.flow = sink
        elif self.compressor_on and self.servicing == "room":
            self.room += (thermal / config.HP_THERMAL_MAX_W) * 0.05 * dt
            self.flow = ctl.target_flow
        else:
            self.flow += (self.room - self.flow) * 0.05 * dt

        # Passive losses -----------------------------------------------------
        self.room += (self.outdoor - self.room) * 0.0010 * dt
        self.dhw += (self.room - self.dhw) * 0.0006 * dt

        # Flags --------------------------------------------------------------
        self._transitions = [
            t for t in self._transitions if self.elapsed - t <= SHORT_CYCLE_WINDOW_S
        ]
        evt = control.setpoint_risk_flags(ctl)
        if self.room <= 0.0:
            evt |= reg.EVT_FROST_DAMAGE
        if len(self._transitions) > SHORT_CYCLE_LIMIT:
            evt |= reg.EVT_SHORT_CYCLE

        self._write(ctl, cop, elec, thermal, speed, evt)

    def _write(self, ctl, cop, elec, thermal, speed, evt) -> None:
        s = self.store
        s.set_scaled("T_outdoor", self.outdoor)
        s.set_scaled("T_flow", self.flow)
        s.set_scaled("T_return", self.flow - 5.0 if self.compressor_on else self.flow)
        s.set_scaled("T_dhw", self.dhw)
        s.set_scaled("T_room", self.room)
        s.set_scaled("P_elec", elec)
        s.set_scaled("P_therm", thermal)
        s.set_scaled("COP", cop if self.compressor_on else 0.0)
        s.set_point("CompSpeed", int(speed * 100) if self.compressor_on else 0)
        if not self.compressor_on:
            cs = reg.CS_OFF
        elif self.servicing == "dhw":
            cs = reg.CS_DHW
        else:
            cs = reg.CS_HEATING
        s.set_point("CompState", cs)
        s.set_point("OpModeActual", ctl.mode)
        s.set_point("SGState", ctl.sg_state)
        s.set_point("Evt", evt)
