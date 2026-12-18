"""Simulation for the VFD-driven water pump.

A light pump/affinity-law model: output frequency ramps toward a target (a pressure
controller in AUTO, a fixed setpoint in MANUAL), and a pump curve turns frequency and
consumer demand into pressure and flow. Running the pump hard against (near) zero flow
dead-heads it — pressure climbs toward the shut-off head; removing the minimum run time
lets the pressure controller short-cycle the motor on and off.
"""

from __future__ import annotations

import math
import random

from .. import config
from ..sunspec.store import RegisterStore
from . import control
from . import registers as reg

RATED_HZ = control.RATED_HZ
OVERPRESSURE_BAR = 6.0
SHORT_CYCLE_WINDOW_S = 60.0
SHORT_CYCLE_LIMIT = 5


class Simulation:
    def __init__(self, store: RegisterStore, *, seed: int | None = None) -> None:
        self.store = store
        self.rng = random.Random(seed)
        self.elapsed = 0.0
        self.freq = 0.0
        self.pressure = 0.0
        self.motor_temp = 25.0
        self.running = False
        self.time_in_state = 1e6
        self._transitions: list[float] = []

    def _demand(self) -> float:
        phase = (self.elapsed % config.SIM_DAY_S) / config.SIM_DAY_S
        d = config.VFD_DEMAND_MEAN_LPM + config.VFD_DEMAND_SWING_LPM * math.sin(2 * math.pi * phase)
        return max(0.0, d + self.rng.gauss(0.0, 1.0))

    def tick(self, dt: float | None = None) -> None:
        dt = config.SIM_TICK_S if dt is None else dt
        self.elapsed += dt
        self.time_in_state += dt

        ctl = control.resolve(self.store)
        demand = self._demand()

        # Desired run state + target frequency -------------------------------
        if not ctl.run:
            desired_run, target = False, 0.0
        elif ctl.mode == reg.PM_MANUAL:
            desired_run = ctl.freq_set > 0
            target = min(ctl.freq_set, ctl.freq_max)
        else:  # AUTO pressure control
            if self.pressure > ctl.pressure_set + 0.15:
                desired_run = False
            elif self.pressure < ctl.pressure_set - 0.15:
                desired_run = True
            else:
                desired_run = self.running
            err = ctl.pressure_set - self.pressure
            target = max(ctl.freq_min, min(ctl.freq_max, ctl.freq_min + 15.0 + err * 60.0))

        # The minimum-run time is a min ON-time: once started the pump must run for it
        # (so the pressure controller can't short-cycle the motor), but it may restart as
        # soon as pressure sags. Zeroing it (the attack) lets it cycle freely.
        changed = False
        if desired_run and not self.running:
            self.running, changed = True, True
        elif (not desired_run) and self.running and self.time_in_state >= ctl.min_run_s:
            self.running, changed = False, True
        if changed:
            self.time_in_state = 0.0
            self._transitions.append(self.elapsed)

        # Frequency ramp -----------------------------------------------------
        goal = target if self.running else 0.0
        step = (ctl.freq_max / ctl.accel_s) * dt
        self.freq += max(-step, min(step, goal - self.freq))
        self.freq = max(0.0, self.freq)

        # Pump hydraulics (affinity laws) ------------------------------------
        frac = self.freq / RATED_HZ
        shutoff = config.VFD_PUMP_MAX_BAR * frac * frac
        max_flow = config.VFD_MAX_FLOW_LPM * frac
        if self.running and max_flow > 0.1:
            flow = min(demand, max_flow)
            p_target = shutoff * (1.0 - (flow / max_flow) ** 2)
        else:
            flow = 0.0
            p_target = shutoff if self.running else 0.0
        self.pressure += (p_target - self.pressure) * 0.5

        # Electrical + thermal ------------------------------------------------
        load = 0.4 + 0.6 * (flow / config.VFD_MAX_FLOW_LPM if config.VFD_MAX_FLOW_LPM else 0)
        p_elec = config.VFD_RATED_W * (frac**3) * load if self.freq > 0 else 0.0
        rated_current = config.VFD_RATED_W / 600.0
        current = p_elec / 600.0
        self.motor_temp += (
            (25.0 + (current / max(rated_current, 0.1)) ** 2 * 70.0 - self.motor_temp) * 0.02 * dt
        )

        # Flags ---------------------------------------------------------------
        self._transitions = [
            t for t in self._transitions if self.elapsed - t <= SHORT_CYCLE_WINDOW_S
        ]
        evt = 0
        if self.pressure > OVERPRESSURE_BAR:
            evt |= reg.EVT_OVERPRESSURE
        if self.running and flow < 2.0 and self.freq > 30.0:
            evt |= reg.EVT_DEADHEAD
        if current > rated_current * 1.1:
            evt |= reg.EVT_OVERCURRENT
        if self.motor_temp > 90.0:
            evt |= reg.EVT_MOTOR_OVERTEMP
        if len(self._transitions) > SHORT_CYCLE_LIMIT:
            evt |= reg.EVT_SHORT_CYCLE

        self._write(flow, current, p_elec, evt)

    def _write(self, flow, current, p_elec, evt) -> None:
        s = self.store
        s.set_scaled("Freq_out", self.freq)
        s.set_point("MotorSpeed", int(self.freq / RATED_HZ * 2900))
        s.set_scaled("MotorCurrent", current)
        s.set_point("P_elec", int(p_elec))
        s.set_scaled("Pressure", max(0.0, self.pressure))
        s.set_scaled("Flow", flow)
        s.set_scaled("MotorTemp", self.motor_temp)
        s.set_point("RunState", reg.RS_RUNNING if self.running else reg.RS_STOPPED)
        s.set_point("Evt", evt)
