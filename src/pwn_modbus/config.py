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

# --- Gateway (ICS: Modbus client -> clean REST/JSON) -----------------------------
PLC_HOST = _str("PLC_HOST", "127.0.0.1")
GATEWAY_BIND = _str("GATEWAY_BIND", "0.0.0.0")
GATEWAY_PORT = _int("GATEWAY_PORT", 8001)
GATEWAY_POLL_S = _float("GATEWAY_POLL_S", 1.0)

# --- HMI (the web dashboard) -----------------------------------------------------
GATEWAY_URL = _str("GATEWAY_URL", "http://127.0.0.1:8001")
HMI_BIND = _str("HMI_BIND", "0.0.0.0")
HMI_PORT = _int("HMI_PORT", 8000)
HMI_PUSH_S = _float("HMI_PUSH_S", 1.0)
