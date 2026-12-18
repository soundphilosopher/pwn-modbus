"""Control and safety policy for the VFD pump drive.

Resolves the writable registers into effective behaviour. As with the other devices,
:data:`~pwn_modbus.config.SAFETY_CLAMP` (default **off**) is the lesson: without it the
drive accepts any frequency ceiling and a zero minimum-run time; with it on, the maximum
frequency is capped at the motor's rating and the anti-short-cycle dwell is restored.
"""

from __future__ import annotations

from dataclasses import dataclass

from .. import config

RATED_HZ = 50.0
SAFE_MIN_RUN_S = 20


@dataclass
class EffectiveControls:
    run: bool
    mode: int
    freq_set: float
    pressure_set: float
    freq_min: float
    freq_max: float
    accel_s: float
    min_run_s: int
    clamped: bool


def resolve(store) -> EffectiveControls:
    run = store.get_point("RunStop") == 1
    mode = store.get_point("Mode")
    freq_set = store.get_scaled("Freq_Set")
    pressure_set = store.get_scaled("Pressure_Set")
    freq_min = store.get_scaled("Freq_Min")
    freq_max = store.get_scaled("Freq_Max")
    accel_s = max(0.1, store.get_scaled("Accel_s"))
    min_run_s = store.get_point("MinRun_s")

    clamped = False
    if config.SAFETY_CLAMP:
        if freq_max > RATED_HZ:
            freq_max, clamped = RATED_HZ, True
        if freq_set > freq_max:
            freq_set, clamped = freq_max, True
        if min_run_s < SAFE_MIN_RUN_S:
            min_run_s, clamped = SAFE_MIN_RUN_S, True

    return EffectiveControls(
        run, mode, freq_set, pressure_set, freq_min, freq_max, accel_s, min_run_s, clamped
    )
