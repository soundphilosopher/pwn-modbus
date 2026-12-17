"""The ICS gateway's REST API.

Polls the PLC over Modbus in the background, caches the decoded telemetry, and exposes
it as JSON. Config POSTs are translated into Modbus writes. This is the only component
the HMI talks to; the HMI never touches Modbus directly.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .. import config
from .modbus_client import PLCLink, decode_telemetry

log = logging.getLogger("pwn_modbus.gateway")


class ConfigUpdate(BaseModel):
    connected: bool | None = None
    power_limit_enabled: bool | None = None
    power_limit_pct: float | None = Field(default=None, ge=0, le=100)
    trip_vmax_v: float | None = None
    trip_vmin_v: float | None = None
    trip_hzmax_hz: float | None = None
    max_power_w: float | None = None


class _State:
    telemetry: dict | None = None
    error: str | None = None


state = _State()


async def _poll_loop(link: PLCLink) -> None:
    while True:
        try:
            store = await link.read_store()
            state.telemetry = decode_telemetry(store)
            state.error = None
        except Exception as exc:  # noqa: BLE001 - surface any link problem to the HMI
            state.error = str(exc)
            log.warning("poll failed: %s", exc)
        await asyncio.sleep(config.GATEWAY_POLL_S)


@asynccontextmanager
async def lifespan(app: FastAPI):
    link = PLCLink(config.PLC_HOST, config.PLC_PORT, config.PLC_UNIT_ID)
    app.state.link = link
    task = asyncio.create_task(_poll_loop(link))
    log.info("gateway polling PLC at %s:%d", config.PLC_HOST, config.PLC_PORT)
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        link.close()


app = FastAPI(title="pwn-modbus ICS gateway", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"ok": state.error is None, "error": state.error}


@app.get("/telemetry")
async def telemetry() -> dict:
    if state.telemetry is None:
        raise HTTPException(503, state.error or "no telemetry yet")
    return state.telemetry


@app.post("/config")
async def set_config(update: ConfigUpdate) -> dict:
    link: PLCLink = app.state.link
    applied: list[str] = []
    try:
        if update.connected is not None:
            await link.write_raw("Ctl_Conn", 1 if update.connected else 0)
            applied.append("connected")
        if update.power_limit_enabled is not None:
            await link.write_raw("Ctl_WMaxLim_Ena", 1 if update.power_limit_enabled else 0)
            applied.append("power_limit_enabled")
        if update.power_limit_pct is not None:
            await link.write_scaled("Ctl_WMaxLimPct", update.power_limit_pct)
            applied.append("power_limit_pct")
        if update.trip_vmax_v is not None:
            await link.write_scaled("Set_VMax", update.trip_vmax_v)
            applied.append("trip_vmax_v")
        if update.trip_vmin_v is not None:
            await link.write_scaled("Set_VMin", update.trip_vmin_v)
            applied.append("trip_vmin_v")
        if update.trip_hzmax_hz is not None:
            await link.write_scaled("Set_HzMax", update.trip_hzmax_hz)
            applied.append("trip_hzmax_hz")
        if update.max_power_w is not None:
            await link.write_scaled("Set_WMax", update.max_power_w)
            applied.append("max_power_w")
    except OSError as exc:
        raise HTTPException(502, f"Modbus write failed: {exc}") from exc
    return {"applied": applied}
