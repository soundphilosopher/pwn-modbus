"""Modbus register map for the simulated air-to-water heat pump.

Heat pumps have no cross-vendor register standard like SunSpec, but real vendor maps
(Dimplex, Stiebel Eltron, NIBE, Daikin, Lambda, Bosch, ...) are strikingly alike: flow /
return / domestic-hot-water / room / outdoor temperatures and their setpoints as scaled
``int16``, an operating-mode enum, compressor state, electrical + thermal power, and
**SG Ready** (Smart Grid Ready) binary inputs. We model a representative vendor-style
holding-register map, reusing the SunSpec builder/point machinery.

Addressing is the same convention as the solar map: a point's ``offset`` is the 0-based
Modbus holding-register address; its human register number is ``40001 + offset``.
"""

from __future__ import annotations

# Reuse the generic point/builder machinery from the SunSpec map.
from ..sunspec.registers import BASE_REGISTER, Point, StringPoint, _Builder  # noqa: F401

# Compressor state.
CS_OFF = 0
CS_HEATING = 1
CS_DHW = 2
CS_DEFROST = 3
CS_COOLING = 4
CS_NAMES = {
    CS_OFF: "OFF",
    CS_HEATING: "HEATING",
    CS_DHW: "HOT WATER",
    CS_DEFROST: "DEFROST",
    CS_COOLING: "COOLING",
}

# Operating mode (operator selectable).
OM_AUTO = 0
OM_HEAT = 1
OM_DHW = 2
OM_OFF = 3
OM_NAMES = {OM_AUTO: "AUTO", OM_HEAT: "HEATING", OM_DHW: "HOT WATER ONLY", OM_OFF: "OFF"}

# Resolved SG Ready state.
SG_NORMAL = 0
SG_BLOCKED = 1
SG_ENCOURAGED = 2
SG_ORDERED = 3
SG_NAMES = {
    SG_NORMAL: "normal",
    SG_BLOCKED: "blocked",
    SG_ENCOURAGED: "encouraged (PV boost)",
    SG_ORDERED: "ordered",
}

# Event/fault bit flags (Evt bitfield).
EVT_FROST_DAMAGE = 1 << 0
EVT_LEGIONELLA_RISK = 1 << 1
EVT_SCALD_RISK = 1 << 2
EVT_SHORT_CYCLE = 1 << 3
EVT_NAMES = {
    EVT_FROST_DAMAGE: "FROST_DAMAGE",
    EVT_LEGIONELLA_RISK: "LEGIONELLA_RISK",
    EVT_SCALD_RISK: "SCALD_RISK",
    EVT_SHORT_CYCLE: "SHORT_CYCLE",
}


def _build() -> list[Point | StringPoint]:
    b = _Builder(start=0)

    # --- Identity -------------------------------------------------------------
    b.add_str("Mn", 16, label="Manufacturer", default="HeatFab Thermal")
    b.add_str("Md", 16, label="Model", default="HF-AW-12")
    b.add_str("SN", 16, label="Serial number", default="HFAW-DEMO-0001")
    b.add_str("Vr", 8, label="Firmware", default="2.1.0")

    # --- Telemetry (read-only) ------------------------------------------------
    b.add("T_outdoor", "i16", sf="T_SF", unit="C", label="Outdoor temperature")
    b.add("T_flow", "i16", sf="T_SF", unit="C", label="Flow temperature")
    b.add("T_return", "i16", sf="T_SF", unit="C", label="Return temperature")
    b.add("T_dhw", "i16", sf="T_SF", unit="C", label="Hot-water tank temperature")
    b.add("T_room", "i16", sf="T_SF", unit="C", label="Room temperature")
    b.add("T_SF", "sf", default=-1)
    b.add("CompState", "enum16", label="Compressor state", default=CS_OFF)
    b.add("CompSpeed", "u16", unit="%", label="Compressor speed")
    b.add("P_elec", "i16", sf="W_SF", unit="W", label="Electrical power")
    b.add("P_therm", "i16", sf="W_SF", unit="W", label="Thermal output")
    b.add("W_SF", "sf", default=0)
    b.add("COP", "u16", sf="COP_SF", unit="", label="Coefficient of performance")
    b.add("COP_SF", "sf", default=-2)
    b.add("OpModeActual", "enum16", label="Active mode", default=OM_AUTO)
    b.add("SGState", "enum16", label="Resolved SG Ready state", default=SG_NORMAL)
    b.add("Evt", "bitfield32", label="Event / fault flags")

    # --- Controls (read/write) ------------------------------------------------
    b.add("OnOff", "enum16", access="rw", label="On (1) / off (0)", default=1)
    b.add("OpMode", "enum16", access="rw", label="Operating mode", default=OM_AUTO)
    b.add(
        "Set_Room",
        "i16",
        access="rw",
        sf="T_SF",
        unit="C",
        label="Target room temperature",
        default=210,
    )  # 21.0 C
    b.add(
        "Set_Flow",
        "i16",
        access="rw",
        sf="T_SF",
        unit="C",
        label="Target flow temperature",
        default=350,
    )  # 35.0 C
    b.add(
        "Set_DHW", "i16", access="rw", sf="T_SF", unit="C", label="Hot-water setpoint", default=550
    )  # 55.0 C
    b.add("SG1", "enum16", access="rw", label="SG Ready input 1", default=0)
    b.add("SG2", "enum16", access="rw", label="SG Ready input 2", default=0)
    b.add("Frost_Ena", "enum16", access="rw", label="Frost protection enable", default=1)
    b.add(
        "Frost_Thr",
        "i16",
        access="rw",
        sf="T_SF",
        unit="C",
        label="Frost protection threshold",
        default=50,
    )  # 5.0 C
    b.add("Legion_Ena", "enum16", access="rw", label="Legionella cycle enable", default=1)
    b.add(
        "Legion_Temp",
        "i16",
        access="rw",
        sf="T_SF",
        unit="C",
        label="Legionella disinfection target",
        default=600,
    )  # 60.0 C
    b.add(
        "MinCycle_s", "u16", access="rw", unit="s", label="Min compressor on/off time", default=300
    )

    return b.points


POINTS_LIST: list[Point | StringPoint] = _build()
POINTS: dict[str, Point | StringPoint] = {p.name: p for p in POINTS_LIST}
TOTAL_REGS: int = POINTS_LIST[-1].offset + POINTS_LIST[-1].width
