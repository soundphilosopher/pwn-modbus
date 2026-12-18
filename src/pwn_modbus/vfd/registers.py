"""Modbus register map for the simulated variable-frequency drive (VFD) water pump.

VFDs are the archetypal Modbus device: nearly every booster set, well pump, circulation
and HVAC pump is driven by one (Danfoss, ABB, Grundfos, Wilo, Schneider Altivar, ...),
and they expose output frequency, motor speed/current, DC-bus voltage, a run/stop command,
a frequency or pressure setpoint, and acceleration / min-run limits over Modbus.

Those limits exist to protect the machine. Zero the minimum run time and the pump
short-cycles itself to death; raise the maximum frequency and command it with no flow path
and you dead-head the pump — pressure spikes with nowhere to go. Both are a few register
writes away.

Addressing follows the same convention as the other maps: a point's ``offset`` is the
0-based Modbus holding-register address; its human register number is ``40001 + offset``.
"""

from __future__ import annotations

from ..sunspec.registers import BASE_REGISTER, Point, StringPoint, _Builder  # noqa: F401

# Run state.
RS_STOPPED = 0
RS_RUNNING = 1
RS_FAULT = 2
RS_NAMES = {RS_STOPPED: "STOPPED", RS_RUNNING: "RUNNING", RS_FAULT: "FAULT"}

# Operating mode.
PM_AUTO = 0  # maintain a pressure setpoint
PM_MANUAL = 1  # hold a fixed output frequency
PM_NAMES = {PM_AUTO: "AUTO (pressure)", PM_MANUAL: "MANUAL (frequency)"}

# Event/fault bit flags (Evt bitfield).
EVT_OVERPRESSURE = 1 << 0
EVT_DEADHEAD = 1 << 1  # running hard against (near) zero flow
EVT_OVERCURRENT = 1 << 2
EVT_MOTOR_OVERTEMP = 1 << 3
EVT_SHORT_CYCLE = 1 << 4
EVT_NAMES = {
    EVT_OVERPRESSURE: "OVERPRESSURE",
    EVT_DEADHEAD: "DEADHEAD",
    EVT_OVERCURRENT: "OVERCURRENT",
    EVT_MOTOR_OVERTEMP: "MOTOR_OVERTEMP",
    EVT_SHORT_CYCLE: "SHORT_CYCLE",
}


def _build() -> list[Point | StringPoint]:
    b = _Builder(start=0)

    # --- Identity -------------------------------------------------------------
    b.add_str("Mn", 16, label="Manufacturer", default="FlowFab Drives")
    b.add_str("Md", 16, label="Model", default="FF-VFD-2K2")
    b.add_str("SN", 16, label="Serial number", default="FFVFD-DEMO-0001")
    b.add_str("Vr", 8, label="Firmware", default="4.0.5")

    # --- Telemetry (read-only) ------------------------------------------------
    b.add("Freq_out", "u16", sf="F_SF", unit="Hz", label="Output frequency")
    b.add("F_SF", "sf", default=-1)
    b.add("MotorSpeed", "u16", unit="rpm", label="Motor speed")
    b.add("MotorCurrent", "u16", sf="A_SF", unit="A", label="Motor current")
    b.add("A_SF", "sf", default=-1)
    b.add("P_elec", "u16", unit="W", label="Electrical power")
    b.add("Pressure", "u16", sf="P_SF", unit="bar", label="Discharge pressure")
    b.add("P_SF", "sf", default=-2)
    b.add("Flow", "u16", sf="Q_SF", unit="L/min", label="Flow rate")
    b.add("Q_SF", "sf", default=-1)
    b.add("DCBus", "u16", unit="V", label="DC-bus voltage", default=565)
    b.add("MotorTemp", "i16", sf="T_SF", unit="C", label="Motor temperature")
    b.add("T_SF", "sf", default=-1)
    b.add("RunState", "enum16", label="Run state", default=RS_STOPPED)
    b.add("Evt", "bitfield32", label="Event / fault flags")

    # --- Controls (read/write) ------------------------------------------------
    b.add("RunStop", "enum16", access="rw", label="Run (1) / stop (0)", default=1)
    b.add("Mode", "enum16", access="rw", label="Operating mode", default=PM_AUTO)
    b.add(
        "Freq_Set",
        "u16",
        access="rw",
        sf="F_SF",
        unit="Hz",
        label="Frequency setpoint",
        default=400,
    )
    b.add(
        "Pressure_Set",
        "u16",
        access="rw",
        sf="P_SF",
        unit="bar",
        label="Pressure setpoint",
        default=300,
    )  # 3.00 bar
    b.add(
        "Freq_Min", "u16", access="rw", sf="F_SF", unit="Hz", label="Minimum frequency", default=200
    )
    b.add(
        "Freq_Max", "u16", access="rw", sf="F_SF", unit="Hz", label="Maximum frequency", default=500
    )
    b.add("Accel_s", "u16", access="rw", unit="s", label="Acceleration ramp", default=5)
    b.add("MinRun_s", "u16", access="rw", unit="s", label="Minimum run time", default=30)

    return b.points


POINTS_LIST: list[Point | StringPoint] = _build()
POINTS: dict[str, Point | StringPoint] = {p.name: p for p in POINTS_LIST}
TOTAL_REGS: int = POINTS_LIST[-1].offset + POINTS_LIST[-1].width
