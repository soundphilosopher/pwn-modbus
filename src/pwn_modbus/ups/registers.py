"""Modbus register map for the simulated UPS (uninterruptible power supply).

Rack and building UPS units (APC, Eaton, Riello, Vertiv, ...) expose Modbus maps with
input/output voltage and frequency, load percentage, battery charge/voltage/temperature,
estimated runtime, and an operating status — plus writable controls for the output relay,
the audible alarm, the charger, and a battery self-test.

A UPS is the last line of defence for the gear it protects — the home network, the NVR,
a server, the heating controls. Switching its output off cuts that gear instantly;
quietly draining or disabling its battery means it fails silently at the next real power
cut. Those are the levers this device hands an attacker.

Addressing follows the same convention as the other maps: a point's ``offset`` is the
0-based Modbus holding-register address; its human register number is ``40001 + offset``.
"""

from __future__ import annotations

from ..sunspec.registers import BASE_REGISTER, Point, StringPoint, _Builder  # noqa: F401

# Operating status.
US_ONLINE = 0  # on mains, load protected, battery charged
US_ON_BATTERY = 1  # mains lost or self-test: load on battery
US_BYPASS = 2  # load on raw mains, unprotected
US_OUTPUT_OFF = 3  # output relay open: protected load has no power
US_FAULT = 4
US_NAMES = {
    US_ONLINE: "ONLINE",
    US_ON_BATTERY: "ON_BATTERY",
    US_BYPASS: "BYPASS",
    US_OUTPUT_OFF: "OUTPUT_OFF",
    US_FAULT: "FAULT",
}

# Event/fault bit flags (Evt bitfield).
EVT_ON_BATTERY = 1 << 0
EVT_LOW_BATTERY = 1 << 1
EVT_OVERLOAD = 1 << 2
EVT_CHARGER_OFF = 1 << 3  # battery will not recharge
EVT_OUTPUT_OFF = 1 << 4  # protected load is dead
EVT_OVERTEMP = 1 << 5
EVT_NAMES = {
    EVT_ON_BATTERY: "ON_BATTERY",
    EVT_LOW_BATTERY: "LOW_BATTERY",
    EVT_OVERLOAD: "OVERLOAD",
    EVT_CHARGER_OFF: "CHARGER_OFF",
    EVT_OUTPUT_OFF: "OUTPUT_OFF",
    EVT_OVERTEMP: "OVERTEMP",
}


def _build() -> list[Point | StringPoint]:
    b = _Builder(start=0)

    # --- Identity -------------------------------------------------------------
    b.add_str("Mn", 16, label="Manufacturer", default="FailSafe Power")
    b.add_str("Md", 16, label="Model", default="FS-UPS-1500")
    b.add_str("SN", 16, label="Serial number", default="FSUP-DEMO-0001")
    b.add_str("Vr", 8, label="Firmware", default="2.0.1")

    # --- Telemetry (read-only) ------------------------------------------------
    b.add("InputV", "u16", unit="V", label="Mains input voltage")
    b.add("OutputV", "u16", unit="V", label="Output voltage")
    b.add("Freq", "u16", sf="F_SF", unit="Hz", label="Output frequency")
    b.add("F_SF", "sf", default=-1)
    b.add("Load", "u16", unit="%", label="Output load")
    b.add("BattCharge", "u16", unit="%", label="Battery charge")
    b.add("BattV", "u16", sf="BV_SF", unit="V", label="Battery voltage")
    b.add("BV_SF", "sf", default=-1)
    b.add("Runtime", "u16", unit="min", label="Estimated runtime remaining")
    b.add("BattTemp", "i16", sf="T_SF", unit="C", label="Battery temperature")
    b.add("T_SF", "sf", default=-1)
    b.add("Status", "enum16", label="Operating status")
    b.add("Evt", "bitfield32", label="Event / fault flags")

    # --- Controls (read/write) ------------------------------------------------
    b.add("Output_Ena", "enum16", access="rw", label="Output relay on (1) / off (0)", default=1)
    b.add("Alarm_Ena", "enum16", access="rw", label="Audible alarm enable", default=1)
    b.add("Charger_Ena", "enum16", access="rw", label="Battery charger enable", default=1)
    b.add("SelfTest", "enum16", access="rw", label="Battery self-test (run on battery)", default=0)
    b.add("LowBatt_Thr", "u16", access="rw", unit="%", label="Low-battery threshold", default=20)
    b.add(
        "Shutdown_Delay",
        "u16",
        access="rw",
        unit="s",
        label="Shutdown delay on low battery",
        default=120,
    )

    return b.points


POINTS_LIST: list[Point | StringPoint] = _build()
POINTS: dict[str, Point | StringPoint] = {p.name: p for p in POINTS_LIST}
TOTAL_REGS: int = POINTS_LIST[-1].offset + POINTS_LIST[-1].width
