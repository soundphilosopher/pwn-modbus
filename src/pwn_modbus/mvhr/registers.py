"""Modbus register map for the simulated MVHR (mechanical ventilation with heat recovery).

Comfort-ventilation units (Zehnder, Helios, Vallox, Brink, ...) expose Modbus maps with
supply/extract/outdoor/exhaust air temperatures, indoor CO2 and humidity, fan speeds, a
heat-recovery efficiency, a summer-bypass flag, and filter status — plus writable fan
level, operating mode, a CO2 target, and the exchanger's frost protection.

Switching ventilation off (or disabling frost protection in winter) has real
consequences: indoor CO2 climbs into the headache/drowsiness range, and an unprotected
heat exchanger can ice up and block. Those are the levers this device hands an attacker.

Addressing follows the same convention as the other maps: a point's ``offset`` is the
0-based Modbus holding-register address; its human register number is ``40001 + offset``.
"""

from __future__ import annotations

from ..sunspec.registers import BASE_REGISTER, Point, StringPoint, _Builder  # noqa: F401

# Operating mode.
VM_AUTO = 0  # demand-controlled: boost fans when CO2 is high
VM_MANUAL = 1  # hold the set fan level
VM_BOOST = 2  # maximum ventilation
VM_AWAY = 3  # trickle ventilation
VM_NAMES = {VM_AUTO: "AUTO", VM_MANUAL: "MANUAL", VM_BOOST: "BOOST", VM_AWAY: "AWAY"}

# Event/fault bit flags (Evt bitfield).
EVT_CO2_HIGH = 1 << 0
EVT_FROST_RISK = 1 << 1  # exchanger icing (frost protection off in the cold)
EVT_FILTER_BLOCKED = 1 << 2
EVT_FAN_OVERSPEED = 1 << 3
EVT_NAMES = {
    EVT_CO2_HIGH: "CO2_HIGH",
    EVT_FROST_RISK: "FROST_RISK",
    EVT_FILTER_BLOCKED: "FILTER_BLOCKED",
    EVT_FAN_OVERSPEED: "FAN_OVERSPEED",
}


def _build() -> list[Point | StringPoint]:
    b = _Builder(start=0)

    # --- Identity -------------------------------------------------------------
    b.add_str("Mn", 16, label="Manufacturer", default="AeroFab Air")
    b.add_str("Md", 16, label="Model", default="AF-MVHR-350")
    b.add_str("SN", 16, label="Serial number", default="AFMV-DEMO-0001")
    b.add_str("Vr", 8, label="Firmware", default="1.2.3")

    # --- Telemetry (read-only) ------------------------------------------------
    b.add("T_outdoor", "i16", sf="T_SF", unit="C", label="Outdoor intake temperature")
    b.add("T_supply", "i16", sf="T_SF", unit="C", label="Supply air temperature")
    b.add("T_extract", "i16", sf="T_SF", unit="C", label="Extract air temperature")
    b.add("T_exhaust", "i16", sf="T_SF", unit="C", label="Exhaust air temperature")
    b.add("T_SF", "sf", default=-1)
    b.add("CO2", "u16", unit="ppm", label="Indoor CO2")
    b.add("RH", "u16", unit="%", label="Indoor relative humidity")
    b.add("FanSupply", "u16", unit="rpm", label="Supply fan speed")
    b.add("FanExtract", "u16", unit="rpm", label="Extract fan speed")
    b.add("HeatRecov", "u16", unit="%", label="Heat-recovery efficiency")
    b.add("P_elec", "u16", unit="W", label="Fan electrical power")
    b.add("BypassActive", "enum16", label="Summer bypass open")
    b.add("FilterRemain", "u16", unit="%", label="Filter life remaining", default=100)
    b.add("Evt", "bitfield32", label="Event / fault flags")

    # --- Controls (read/write) ------------------------------------------------
    b.add("OnOff", "enum16", access="rw", label="On (1) / off (0)", default=1)
    b.add("Mode", "enum16", access="rw", label="Operating mode", default=VM_AUTO)
    b.add("FanLevel", "u16", access="rw", unit="%", label="Fan level", default=50)
    b.add("Set_CO2", "u16", access="rw", unit="ppm", label="CO2 boost threshold", default=800)
    b.add("Bypass_Ena", "enum16", access="rw", label="Summer bypass enable", default=1)
    b.add("Frost_Ena", "enum16", access="rw", label="Exchanger frost protection", default=1)
    b.add(
        "Frost_Thr",
        "i16",
        access="rw",
        sf="T_SF",
        unit="C",
        label="Frost protection threshold",
        default=-30,
    )  # -3.0 C

    return b.points


POINTS_LIST: list[Point | StringPoint] = _build()
POINTS: dict[str, Point | StringPoint] = {p.name: p for p in POINTS_LIST}
TOTAL_REGS: int = POINTS_LIST[-1].offset + POINTS_LIST[-1].width
