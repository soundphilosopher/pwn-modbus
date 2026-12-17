"""Modbus register map for the simulated grid-connection energy meter.

Real residential/commercial energy meters (Eastron SDM, Carlo Gavazzi, Schneider iEM,
Janitza, ...) almost universally speak Modbus RTU/TCP with very similar maps: per-phase
voltages and currents, frequency, signed total active power (import positive / export
negative), power factor, and import/export energy accumulators. They also expose a few
**writable configuration** registers — most importantly the **CT ratio / scaling factor**
used to calibrate the measurement.

That calibration register is the interesting attack surface. An attacker doesn't have to
win a race to overwrite a continuously-measured value; corrupting the CT ratio makes
*every* subsequent reading wrong, persistently — and because a home-energy manager trusts
this meter to decide when there is PV surplus, a lie here propagates into automation.

Addressing is the same convention as the other maps: a point's ``offset`` is the 0-based
Modbus holding-register address; its human register number is ``40001 + offset``.
"""

from __future__ import annotations

from ..sunspec.registers import BASE_REGISTER, Point, StringPoint, _Builder  # noqa: F401

# Event/fault bit flags (Evt bitfield).
EVT_REVERSE_POWER = 1 << 0  # exporting to grid (informational)
EVT_MISCALIBRATED = 1 << 1  # CT ratio far from unity — reading is untrustworthy
EVT_NAMES = {
    EVT_REVERSE_POWER: "REVERSE_POWER",
    EVT_MISCALIBRATED: "MISCALIBRATED",
}

# CT ratio is stored as a milli-unit integer (1000 = x1.000). A real meter would hold a
# primary/secondary turns ratio; we model the net effect as a single scaling multiplier.
CT_RATIO_UNITY = 1000


def _build() -> list[Point | StringPoint]:
    b = _Builder(start=0)

    # --- Identity -------------------------------------------------------------
    b.add_str("Mn", 16, label="Manufacturer", default="GridWatch Metering")
    b.add_str("Md", 16, label="Model", default="GW-3P-MID")
    b.add_str("SN", 16, label="Serial number", default="GW3P-DEMO-0001")
    b.add_str("Vr", 8, label="Firmware", default="3.0.1")

    # --- Telemetry (read-only) ------------------------------------------------
    b.add("V_L1", "u16", sf="V_SF", unit="V", label="Voltage L1-N")
    b.add("V_L2", "u16", sf="V_SF", unit="V", label="Voltage L2-N")
    b.add("V_L3", "u16", sf="V_SF", unit="V", label="Voltage L3-N")
    b.add("V_SF", "sf", default=-1)
    b.add("Freq", "u16", sf="Hz_SF", unit="Hz", label="Line frequency")
    b.add("Hz_SF", "sf", default=-2)
    b.add("P_total", "i32", sf="W_SF", unit="W", label="Total active power (import +, export -)")
    b.add("W_SF", "sf", default=0)
    b.add("PF", "i16", sf="PF_SF", unit="", label="Power factor")
    b.add("PF_SF", "sf", default=-3)
    b.add("E_import", "acc32", sf="E_SF", unit="Wh", label="Imported energy")
    b.add("E_export", "acc32", sf="E_SF", unit="Wh", label="Exported energy")
    b.add("E_SF", "sf", default=0)
    b.add("Evt", "bitfield32", label="Event / status flags")

    # --- Configuration (read/write) -------------------------------------------
    # The CT ratio is a calibration multiplier. Default 1000 = x1.000. Everything the
    # meter reports is scaled by it, so corrupting it persistently falsifies every value.
    b.add("CT_Ratio", "u16", access="rw", sf="CT_SF", label="CT ratio", default=CT_RATIO_UNITY)
    b.add("CT_SF", "sf", default=-3)
    # A calibration offset/bias trim (W), added after scaling. Real meters expose a small
    # trim here; writing a big one lets an attacker invent export that does not exist.
    b.add("P_Offset", "i32", access="rw", sf="W_SF", unit="W", label="Power offset trim", default=0)

    return b.points


POINTS_LIST: list[Point | StringPoint] = _build()
POINTS: dict[str, Point | StringPoint] = {p.name: p for p in POINTS_LIST}
TOTAL_REGS: int = POINTS_LIST[-1].offset + POINTS_LIST[-1].width
