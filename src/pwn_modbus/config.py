"""Centralized, environment-driven configuration.

Every component reads its wiring from the environment so the same code runs both as
local processes and inside Docker Compose. Defaults assume a local, all-on-localhost
developer setup.
"""

from __future__ import annotations

import os


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ[name])
    except (KeyError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ[name])
    except (KeyError, ValueError):
        return default


def _str(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


# --- PLC (the simulated inverter, a Modbus/TCP server) ---------------------------
PLC_BIND = _str("PLC_BIND", "0.0.0.0")
PLC_PORT = _int("PLC_PORT", 5020)  # 502 in containers; 5020 locally (no root needed)
PLC_UNIT_ID = _int("PLC_UNIT_ID", 1)

# Simulation pacing. A full "solar day" is compressed so the demo visibly moves.
SIM_TICK_S = _float("SIM_TICK_S", 1.0)
SIM_DAY_S = _float("SIM_DAY_S", 120.0)  # one simulated day every 2 minutes
SIM_PV_PEAK_W = _float("SIM_PV_PEAK_W", 10000.0)  # nameplate peak DC power

# Deliberately-weak safety: when False (default) the PLC accepts dangerous setpoints,
# which is the whole point of the demo. Set SAFETY_CLAMP=1 to show the "safe" variant.
SAFETY_CLAMP = _bool("SAFETY_CLAMP", False)

# --- Heat pump (a second simulated PLC: Modbus/TCP server) -----------------------
HEATPUMP_BIND = _str("HEATPUMP_BIND", "0.0.0.0")
HEATPUMP_PORT = _int("HEATPUMP_PORT", 5021)  # 502 in its container; 5021 locally
HEATPUMP_UNIT_ID = _int("HEATPUMP_UNIT_ID", 1)

# Thermal simulation.
SIM_OUTDOOR_MEAN_C = _float("SIM_OUTDOOR_MEAN_C", 2.0)  # winter: heating demand exists
SIM_OUTDOOR_SWING_C = _float("SIM_OUTDOOR_SWING_C", 5.0)  # day/night amplitude
HP_THERMAL_MAX_W = _float("HP_THERMAL_MAX_W", 9000.0)  # peak thermal output
DHW_SAFE_MIN_C = _float("DHW_SAFE_MIN_C", 55.0)  # below -> Legionella risk
DHW_SAFE_MAX_C = _float("DHW_SAFE_MAX_C", 60.0)  # above -> scald risk

# --- Energy meter (a third simulated PLC: grid-connection meter) -----------------
METER_BIND = _str("METER_BIND", "0.0.0.0")
METER_PORT = _int("METER_PORT", 5022)  # 502 in its container; 5022 locally
METER_UNIT_ID = _int("METER_UNIT_ID", 1)
METER_BASE_LOAD_W = _float("METER_BASE_LOAD_W", 1500.0)  # household base load at the meter

# --- MVHR ventilation (a fourth simulated PLC) -----------------------------------
MVHR_BIND = _str("MVHR_BIND", "0.0.0.0")
MVHR_PORT = _int("MVHR_PORT", 5023)  # 502 in its container; 5023 locally
MVHR_UNIT_ID = _int("MVHR_UNIT_ID", 1)
MVHR_CO2_GEN_PPM_S = _float("MVHR_CO2_GEN_PPM_S", 2.5)  # occupant CO2 generation (compressed)
MVHR_VENT_K = _float("MVHR_VENT_K", 0.015)  # ventilation removal constant at full fans
MVHR_FAN_MAX_W = _float("MVHR_FAN_MAX_W", 200.0)  # fan power at 100%

# --- VFD water pump (a fifth simulated PLC) ---------------------------------------
VFD_BIND = _str("VFD_BIND", "0.0.0.0")
VFD_PORT = _int("VFD_PORT", 5024)  # 502 in its container; 5024 locally
VFD_UNIT_ID = _int("VFD_UNIT_ID", 1)
VFD_PUMP_MAX_BAR = _float("VFD_PUMP_MAX_BAR", 5.0)  # shut-off head at rated speed
VFD_MAX_FLOW_LPM = _float("VFD_MAX_FLOW_LPM", 60.0)  # max flow at rated speed
VFD_RATED_W = _float("VFD_RATED_W", 2200.0)  # motor rated power
VFD_DEMAND_MEAN_LPM = _float("VFD_DEMAND_MEAN_LPM", 20.0)  # average consumer draw
VFD_DEMAND_SWING_LPM = _float("VFD_DEMAND_SWING_LPM", 18.0)  # draw variation over the day

# --- UPS (a sixth simulated PLC) -------------------------------------------------
UPS_BIND = _str("UPS_BIND", "0.0.0.0")
UPS_PORT = _int("UPS_PORT", 5025)  # 502 in its container; 5025 locally
UPS_UNIT_ID = _int("UPS_UNIT_ID", 1)
UPS_RATED_W = _float("UPS_RATED_W", 900.0)  # power the load would draw at 100 %
UPS_LOAD_MEAN_PCT = _float("UPS_LOAD_MEAN_PCT", 35.0)  # average protected-load level
UPS_BATTERY_WH = _float("UPS_BATTERY_WH", 450.0)  # usable battery energy
UPS_CHARGE_W = _float("UPS_CHARGE_W", 120.0)  # recharge rate on mains

# --- EV charger (a seventh simulated PLC: an EVSE wallbox) ------------------------
EVCHARGER_BIND = _str("EVCHARGER_BIND", "0.0.0.0")
EVCHARGER_PORT = _int("EVCHARGER_PORT", 5026)  # 502 in its container; 5026 locally
EVCHARGER_UNIT_ID = _int("EVCHARGER_UNIT_ID", 1)
EVSE_VOLTAGE = _float("EVSE_VOLTAGE", 230.0)  # per-phase supply voltage
EVSE_SUPPLY_A = _float("EVSE_SUPPLY_A", 25.0)  # per-phase current budget for the car
EVSE_CAR_MAX_A = _float("EVSE_CAR_MAX_A", 32.0)  # the vehicle's onboard-charger limit
EVSE_BATTERY_WH = _float("EVSE_BATTERY_WH", 60000.0)  # EV battery energy
EVSE_START_SOC = _float("EVSE_START_SOC", 55.0)  # state of charge at start (%)

# --- Gateway (ICS: Modbus client -> clean REST/JSON) -----------------------------
PLC_HOST = _str("PLC_HOST", "127.0.0.1")
HEATPUMP_HOST = _str("HEATPUMP_HOST", "127.0.0.1")
METER_HOST = _str("METER_HOST", "127.0.0.1")
MVHR_HOST = _str("MVHR_HOST", "127.0.0.1")
VFD_HOST = _str("VFD_HOST", "127.0.0.1")
UPS_HOST = _str("UPS_HOST", "127.0.0.1")
EVCHARGER_HOST = _str("EVCHARGER_HOST", "127.0.0.1")

# Home energy manager: when PV surplus exceeds the threshold, nudge the heat pump
# into SG Ready "encouraged" so it soaks the surplus into the hot-water tank.
HEMS_ENABLE = _bool("HEMS_ENABLE", True)
HEMS_SURPLUS_W = _float("HEMS_SURPLUS_W", 2000.0)
GATEWAY_BIND = _str("GATEWAY_BIND", "0.0.0.0")
GATEWAY_PORT = _int("GATEWAY_PORT", 8001)
GATEWAY_POLL_S = _float("GATEWAY_POLL_S", 1.0)

# --- HMI (the web dashboard) -----------------------------------------------------
GATEWAY_URL = _str("GATEWAY_URL", "http://127.0.0.1:8001")
HMI_BIND = _str("HMI_BIND", "0.0.0.0")
HMI_PORT = _int("HMI_PORT", 8000)
HMI_PUSH_S = _float("HMI_PUSH_S", 1.0)

# --- Attacker terminal (the browser-based hacker console) -------------------------
ATTACKER_WEB_BIND = _str("ATTACKER_WEB_BIND", "0.0.0.0")
ATTACKER_WEB_PORT = _int("ATTACKER_WEB_PORT", 1337)
# How the terminal reaches the PLCs: "docker" addresses them by compose service name on
# port 502 (set in docker-compose.yml); "local" lets pwn-attacker auto-pick the localhost
# port per scenario, for `uv run pwn-attacker-web` against a locally running lab.
ATTACKER_MODE = _str("ATTACKER_MODE", "local")
