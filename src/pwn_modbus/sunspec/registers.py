"""SunSpec register map for the simulated solar inverter.

This models a realistic SunSpec Modbus device, the standard used by real inverters
(SMA, Fronius, SolarEdge, Huawei, ...). A SunSpec client "discovers" a device like
this by reading the ``SunS`` marker at the base register, then walking a chain of
model blocks (each ``[model-id][length][body...]``) until the ``0xFFFF`` end marker.

We implement four blocks:

* **Model 1** - Common block: manufacturer / model / serial strings.
* **Model 103** - Three-phase inverter telemetry: AC power, currents, voltages,
  frequency, lifetime energy, DC side, temperatures, operating state.
* **Model 123** - Immediate inverter controls: ``Conn`` (connect/disconnect) and
  ``WMaxLimPct`` (power output limit %). These are the *legitimate* actuators.
* **Model 64200** - A vendor-specific settings block (safety trip points). SunSpec
  reserves the 64xxx id range for vendors. These are the "critical values" an
  operator configures — and which an attacker can rewrite.

Addressing note: SunSpec's "register 40001" is the first Modbus *holding register*.
In pymodbus's 0-based address space that is address 0. So throughout this project a
point's ``offset`` is the 0-based Modbus address, and its human SunSpec register
number is ``40001 + offset``.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import codec

BASE_REGISTER = 40001  # SunSpec register number of offset 0 (first holding register)

# Model ids.
MODEL_COMMON = 1
MODEL_INVERTER = 103  # three-phase
MODEL_CONTROLS = 123
MODEL_SETTINGS = 64200  # vendor-specific
MODEL_METER = 64202  # vendor-specific site meter
MODEL_END = 0xFFFF

# Operating-state (St) enumeration from the SunSpec inverter model.
ST_OFF = 1
ST_SLEEPING = 2
ST_STARTING = 3
ST_MPPT = 4  # running / tracking, i.e. producing
ST_THROTTLED = 5
ST_SHUTTING_DOWN = 6
ST_FAULT = 7
ST_STANDBY = 8

ST_NAMES = {
    ST_OFF: "OFF",
    ST_SLEEPING: "SLEEPING",
    ST_STARTING: "STARTING",
    ST_MPPT: "MPPT (producing)",
    ST_THROTTLED: "THROTTLED",
    ST_SHUTTING_DOWN: "SHUTTING_DOWN",
    ST_FAULT: "FAULT",
    ST_STANDBY: "STANDBY",
}

# Register-word width per type.
_WIDTH = {
    "u16": 1,
    "i16": 1,
    "sf": 1,
    "enum16": 1,
    "bitfield16": 1,
    "u32": 2,
    "i32": 2,
    "acc32": 2,
    "bitfield32": 2,
}


@dataclass
class Point:
    """One SunSpec point (register field)."""

    name: str
    type: str
    offset: int  # 0-based Modbus address
    width: int
    access: str = "r"  # "r" or "rw"
    sf: str | None = None  # name of the scale-factor point, if scaled
    unit: str = ""
    label: str = ""
    default: int = 0

    @property
    def sunspec_register(self) -> int:
        return BASE_REGISTER + self.offset

    def encode(self, value: int) -> list[int]:
        if self.type in ("u16", "enum16", "bitfield16"):
            return codec.encode_u16(value)
        if self.type == "i16":
            return codec.encode_i16(value)
        if self.type == "sf":
            return codec.encode_sf(value)
        if self.type in ("u32", "bitfield32"):
            return codec.encode_u32(value)
        if self.type == "acc32":
            return codec.encode_acc32(value)
        if self.type == "i32":
            return codec.encode_i32(value)
        raise ValueError(f"cannot encode type {self.type}")

    def decode(self, regs: list[int]) -> int:
        if self.type in ("u16", "enum16", "bitfield16"):
            return codec.decode_u16(regs)
        if self.type == "i16":
            return codec.decode_i16(regs)
        if self.type == "sf":
            return codec.decode_i16(regs)
        if self.type in ("u32", "bitfield32"):
            return codec.decode_u32(regs)
        if self.type == "acc32":
            return codec.decode_acc32(regs)
        if self.type == "i32":
            return codec.decode_i32(regs)
        raise ValueError(f"cannot decode type {self.type}")


@dataclass
class StringPoint:
    name: str
    offset: int
    width: int  # registers
    access: str = "r"
    label: str = ""
    default: str = ""

    type: str = "string"
    sf: str | None = None
    unit: str = ""

    @property
    def sunspec_register(self) -> int:
        return BASE_REGISTER + self.offset


class _Builder:
    """Lays points out sequentially, assigning 0-based offsets as it goes."""

    def __init__(self, start: int = 0) -> None:
        self.offset = start
        self.points: list[Point | StringPoint] = []

    def add(self, name: str, type_: str, **kw) -> Point:
        p = Point(name=name, type=type_, offset=self.offset, width=_WIDTH[type_], **kw)
        self.points.append(p)
        self.offset += p.width
        return p

    def add_str(self, name: str, regs: int, **kw) -> StringPoint:
        p = StringPoint(name=name, offset=self.offset, width=regs, **kw)
        self.points.append(p)
        self.offset += regs
        return p

    def pad(self, regs: int) -> None:
        self.offset += regs


def _build() -> list[Point | StringPoint]:
    b = _Builder(start=0)

    # --- SunSpec identity marker (2 regs, not part of any model) --------------
    b.add("SunS_1", "u16", label="SunSpec marker hi", default=(codec.SUNS_MARKER >> 16))
    b.add("SunS_2", "u16", label="SunSpec marker lo", default=(codec.SUNS_MARKER & 0xFFFF))

    # --- Model 1: Common block (length 66) ------------------------------------
    b.add("C_ID", "u16", label="Model 1 id", default=MODEL_COMMON)
    b.add("C_L", "u16", label="Model 1 length", default=66)
    b.add_str("C_Mn", 16, label="Manufacturer", default="SunnyFab Energy")
    b.add_str("C_Md", 16, label="Model", default="SF-10K-TL")
    b.add_str("C_Opt", 8, label="Options", default="")
    b.add_str("C_Vr", 8, label="Firmware", default="1.4.2")
    b.add_str("C_SN", 16, label="Serial number", default="SF10K-DEMO-0001")
    b.add("C_DA", "u16", label="Modbus device address", default=1)
    b.pad(1)  # Pad

    # --- Model 103: Three-phase inverter (length 50) --------------------------
    b.add("I_ID", "u16", label="Model 103 id", default=MODEL_INVERTER)
    b.add("I_L", "u16", label="Model 103 length", default=50)
    b.add("I_A", "u16", sf="I_A_SF", unit="A", label="AC current total")
    b.add("I_AphA", "u16", sf="I_A_SF", unit="A", label="AC current L1")
    b.add("I_AphB", "u16", sf="I_A_SF", unit="A", label="AC current L2")
    b.add("I_AphC", "u16", sf="I_A_SF", unit="A", label="AC current L3")
    b.add("I_A_SF", "sf", default=-2)
    b.add("I_PPVphAB", "u16", sf="I_V_SF", unit="V", label="Voltage L1-L2")
    b.add("I_PPVphBC", "u16", sf="I_V_SF", unit="V", label="Voltage L2-L3")
    b.add("I_PPVphCA", "u16", sf="I_V_SF", unit="V", label="Voltage L3-L1")
    b.add("I_PhVphA", "u16", sf="I_V_SF", unit="V", label="Voltage L1-N")
    b.add("I_PhVphB", "u16", sf="I_V_SF", unit="V", label="Voltage L2-N")
    b.add("I_PhVphC", "u16", sf="I_V_SF", unit="V", label="Voltage L3-N")
    b.add("I_V_SF", "sf", default=-1)
    b.add("I_W", "i16", sf="I_W_SF", unit="W", label="AC power")
    b.add("I_W_SF", "sf", default=0)
    b.add("I_Hz", "u16", sf="I_Hz_SF", unit="Hz", label="Line frequency")
    b.add("I_Hz_SF", "sf", default=-2)
    b.add("I_VA", "i16", sf="I_VA_SF", unit="VA", label="Apparent power")
    b.add("I_VA_SF", "sf", default=0)
    b.add("I_VAr", "i16", sf="I_VAr_SF", unit="var", label="Reactive power")
    b.add("I_VAr_SF", "sf", default=0)
    b.add("I_PF", "i16", sf="I_PF_SF", unit="%", label="Power factor")
    b.add("I_PF_SF", "sf", default=-2)
    b.add("I_WH", "acc32", sf="I_WH_SF", unit="Wh", label="Lifetime energy")
    b.add("I_WH_SF", "sf", default=0)
    b.add("I_DCA", "u16", sf="I_DCA_SF", unit="A", label="DC current")
    b.add("I_DCA_SF", "sf", default=-2)
    b.add("I_DCV", "u16", sf="I_DCV_SF", unit="V", label="DC voltage")
    b.add("I_DCV_SF", "sf", default=-1)
    b.add("I_DCW", "i16", sf="I_DCW_SF", unit="W", label="DC power")
    b.add("I_DCW_SF", "sf", default=0)
    b.add("I_TmpCab", "i16", sf="I_Tmp_SF", unit="C", label="Cabinet temperature")
    b.add("I_TmpSnk", "i16", sf="I_Tmp_SF", unit="C", label="Heatsink temperature")
    b.add("I_TmpTrns", "i16", sf="I_Tmp_SF", unit="C", label="Transformer temperature")
    b.add("I_TmpOt", "i16", sf="I_Tmp_SF", unit="C", label="Other temperature")
    b.add("I_Tmp_SF", "sf", default=-1)
    b.add("I_St", "enum16", unit="", label="Operating state", default=ST_OFF)
    b.add("I_StVnd", "enum16", label="Vendor operating state")
    b.add("I_Evt1", "bitfield32", label="Event flags 1")
    b.add("I_Evt2", "bitfield32", label="Event flags 2")
    b.add("I_EvtVnd1", "bitfield32", label="Vendor events 1")
    b.add("I_EvtVnd2", "bitfield32", label="Vendor events 2")
    b.add("I_EvtVnd3", "bitfield32", label="Vendor events 3")
    b.add("I_EvtVnd4", "bitfield32", label="Vendor events 4")

    # --- Model 123: Immediate controls (length 24) ----------------------------
    b.add("Ctl_ID", "u16", label="Model 123 id", default=MODEL_CONTROLS)
    b.add("Ctl_L", "u16", label="Model 123 length", default=24)
    b.add("Ctl_Conn_WinTms", "u16", access="rw", unit="s", label="Connect window")
    b.add("Ctl_Conn_RvrtTms", "u16", access="rw", unit="s", label="Connect revert")
    b.add("Ctl_Conn", "enum16", access="rw", label="Connect (1=on,0=off)", default=1)
    b.add(
        "Ctl_WMaxLimPct",
        "u16",
        access="rw",
        sf="Ctl_WMaxLimPct_SF",
        unit="%",
        label="Power output limit",
        default=100,
    )
    b.add("Ctl_WMaxLimPct_WinTms", "u16", access="rw", unit="s", label="Limit window")
    b.add("Ctl_WMaxLimPct_RvrtTms", "u16", access="rw", unit="s", label="Limit revert")
    b.add("Ctl_WMaxLimPct_RmpTms", "u16", access="rw", unit="s", label="Limit ramp")
    b.add("Ctl_WMaxLim_Ena", "enum16", access="rw", label="Power limit enable", default=0)
    b.add("Ctl_OutPFSet", "i16", access="rw", label="PF setpoint")
    b.add("Ctl_OutPFSet_WinTms", "u16", access="rw")
    b.add("Ctl_OutPFSet_RvrtTms", "u16", access="rw")
    b.add("Ctl_OutPFSet_RmpTms", "u16", access="rw")
    b.add("Ctl_OutPFSet_Ena", "enum16", access="rw")
    b.add("Ctl_VArWMaxPct", "i16", access="rw")
    b.add("Ctl_VArMaxPct", "i16", access="rw")
    b.add("Ctl_VArAvalPct", "i16", access="rw")
    b.add("Ctl_VArPct_WinTms", "u16", access="rw")
    b.add("Ctl_VArPct_RvrtTms", "u16", access="rw")
    b.add("Ctl_VArPct_RmpTms", "u16", access="rw")
    b.add("Ctl_VArPct_Mod", "enum16", access="rw")
    b.add("Ctl_VArPct_Ena", "enum16", access="rw")
    b.add("Ctl_WMaxLimPct_SF", "sf", default=0)
    b.add("Ctl_OutPFSet_SF", "sf", default=-2)
    b.add("Ctl_VArPct_SF", "sf", default=0)

    # --- Model 64200: Vendor safety settings (length 7) -----------------------
    # The "critical values" an operator sets and an attacker abuses.
    b.add("Set_ID", "u16", label="Model 64200 id", default=MODEL_SETTINGS)
    b.add("Set_L", "u16", label="Model 64200 length", default=7)
    b.add(
        "Set_VMax",
        "u16",
        access="rw",
        sf="Set_V_SF",
        unit="V",
        label="Over-voltage trip",
        default=253,
    )
    b.add(
        "Set_VMin",
        "u16",
        access="rw",
        sf="Set_V_SF",
        unit="V",
        label="Under-voltage trip",
        default=207,
    )
    b.add(
        "Set_HzMax",
        "u16",
        access="rw",
        sf="Set_Hz_SF",
        unit="Hz",
        label="Over-frequency trip",
        default=5100,
    )
    b.add(
        "Set_WMax",
        "u16",
        access="rw",
        sf="Set_W_SF",
        unit="W",
        label="Max power setpoint",
        default=10000,
    )
    b.add("Set_V_SF", "sf", default=0)
    b.add("Set_Hz_SF", "sf", default=-2)
    b.add("Set_W_SF", "sf", default=0)

    # --- Model 64202: Vendor site meter (length 3) ----------------------------
    # A real plant reads household load from a separate meter (SunSpec model 20x).
    # We model a minimal one so "power used" and "power saved" are genuine telemetry
    # that travels over Modbus, not numbers invented in the browser.
    b.add("Me_ID", "u16", label="Model 64202 id", default=MODEL_METER)
    b.add("Me_L", "u16", label="Model 64202 length", default=3)
    b.add("Me_W", "i16", sf="Me_W_SF", unit="W", label="Site load (power used)")
    b.add("Me_Exported", "i16", sf="Me_W_SF", unit="W", label="Exported surplus (power saved)")
    b.add("Me_W_SF", "sf", default=0)

    # --- End marker -----------------------------------------------------------
    b.add("End_ID", "u16", label="End model marker", default=MODEL_END)
    b.add("End_L", "u16", label="End length", default=0)

    return b.points


POINTS_LIST: list[Point | StringPoint] = _build()
POINTS: dict[str, Point | StringPoint] = {p.name: p for p in POINTS_LIST}
TOTAL_REGS: int = POINTS_LIST[-1].offset + POINTS_LIST[-1].width


def point(name: str) -> Point | StringPoint:
    return POINTS[name]
