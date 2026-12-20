"""Modbus register map for the simulated EV charger (EVSE) wallbox.

Home wallboxes are overwhelmingly Modbus-controlled on the local side (KEBA, go-e, Alfen,
ABB, Wallbox, Mennekes, Schneider, ...). OCPP is the *cloud* protocol; Modbus/TCP is how a
home-energy manager talks to the box on the LAN. There is no single cross-vendor map, but
they are all alike: live voltage/current/power and session energy as telemetry, plus a
small set of writable controls — an enable/start command and, crucially, a **charging
current limit** in amps.

That current limit exists so a home-energy manager can do **dynamic load management (DLM)**:
turn the car's draw down when the house load is high so the main fuse doesn't trip, and up
when there's spare capacity (or PV surplus). The box trusts whatever that limit says. Raise
it past the supply's budget and disable DLM and you overload the connection — the main
breaker trips (or, worse, the cable runs over its rating). Pin it to the minimum and the car
charges at a trickle; command stop and it never charges at all. All a few register writes
away, with no authentication.

Addressing follows the same convention as the other maps: a point's ``offset`` is the
0-based Modbus holding-register address; its human register number is ``40001 + offset``.
"""

from __future__ import annotations

from ..sunspec.registers import BASE_REGISTER, Point, StringPoint, _Builder  # noqa: F401

# Charger state.
ES_IDLE = 0  # no vehicle connected
ES_CONNECTED = 1  # vehicle plugged in, not drawing
ES_CHARGING = 2  # delivering energy
ES_SUSPENDED = 3  # paused (disabled, or offered 0 A)
ES_FAULT = 4  # fault / upstream breaker tripped
ES_NAMES = {
    ES_IDLE: "IDLE",
    ES_CONNECTED: "CONNECTED",
    ES_CHARGING: "CHARGING",
    ES_SUSPENDED: "SUSPENDED",
    ES_FAULT: "FAULT",
}

# Phase mode.
PH_SINGLE = 1
PH_THREE = 3
PH_NAMES = {PH_SINGLE: "1-phase", PH_THREE: "3-phase"}

# Event/fault bit flags (Evt bitfield).
EVT_OVERLOAD = 1 << 0  # drawing more than the supply's current budget (main-fuse risk)
EVT_DLM_DEFEATED = 1 << 1  # over budget *with* dynamic load management switched off
EVT_OVERTEMP = 1 << 2  # connector/cable over temperature
EVT_BREAKER_TRIP = 1 << 3  # the upstream breaker has tripped
EVT_NAMES = {
    EVT_OVERLOAD: "OVERLOAD",
    EVT_DLM_DEFEATED: "DLM_DEFEATED",
    EVT_OVERTEMP: "OVERTEMP",
    EVT_BREAKER_TRIP: "BREAKER_TRIP",
}


def _build() -> list[Point | StringPoint]:
    b = _Builder(start=0)

    # --- Identity -------------------------------------------------------------
    b.add_str("Mn", 16, label="Manufacturer", default="VoltFab EVSE")
    b.add_str("Md", 16, label="Model", default="VF-WB-22")
    b.add_str("SN", 16, label="Serial number", default="VFWB-DEMO-0001")
    b.add_str("Vr", 8, label="Firmware", default="2.1.0")

    # --- Telemetry (read-only) ------------------------------------------------
    b.add("V_ac", "u16", unit="V", label="Supply voltage", default=230)
    b.add("Current", "u16", sf="A_SF", unit="A", label="Charging current (per phase)")
    b.add("A_SF", "sf", default=-1)
    b.add("Power", "u16", unit="W", label="Charging power")
    b.add("Phases", "u16", label="Active phases", default=3)
    b.add("Energy_Wh", "acc32", unit="Wh", label="Session energy")
    b.add("Energy_Total", "acc32", unit="Wh", label="Lifetime energy")
    b.add("SoC", "u16", unit="%", label="Vehicle battery (estimated)", default=55)
    b.add("Temp", "i16", sf="T_SF", unit="C", label="Connector temperature")
    b.add("T_SF", "sf", default=-1)
    b.add("State", "enum16", label="Charger state", default=ES_IDLE)
    b.add("Evt", "bitfield32", label="Event / fault flags")

    # --- Controls (read/write) ------------------------------------------------
    b.add("ChargeEnable", "enum16", access="rw", label="Charge enable (1=on,0=off)", default=1)
    b.add(
        "Cur_Set",
        "u16",
        access="rw",
        sf="A_SF",
        unit="A",
        label="Charging current limit",
        default=160,
    )  # 16.0 A
    b.add(
        "Cur_HwMax",
        "u16",
        access="rw",
        sf="A_SF",
        unit="A",
        label="Cable/connector current rating",
        default=320,
    )  # 32.0 A
    b.add("PhaseMode", "enum16", access="rw", label="Phase mode (1 or 3)", default=PH_THREE)
    b.add("DLM_Ena", "enum16", access="rw", label="Dynamic load management", default=1)

    return b.points


POINTS_LIST: list[Point | StringPoint] = _build()
POINTS: dict[str, Point | StringPoint] = {p.name: p for p in POINTS_LIST}
TOTAL_REGS: int = POINTS_LIST[-1].offset + POINTS_LIST[-1].width
