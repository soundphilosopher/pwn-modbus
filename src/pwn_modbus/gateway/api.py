"""The ICS gateway's REST API.

Polls both PLCs (solar inverter + heat pump) over Modbus, caches the decoded telemetry
with a combined home-energy summary, and exposes it as JSON. Config POSTs are routed to
the right device and translated into Modbus writes. The gateway also runs the home-energy
manager (HEMS): when PV surplus is high it nudges the heat pump into SG Ready "encouraged"
so the surplus is stored as hot water.

This is the only component the HMI talks to; the HMI never touches Modbus directly.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .. import config
from ..heatpump import registers as hp
from ..sunspec import registers as solar_reg
from .modbus_client import DeviceLink, decode_heatpump, decode_solar

log = logging.getLogger("pwn_modbus.gateway")


class SolarConfig(BaseModel):
    connected: bool | None = None
    power_limit_enabled: bool | None = None
    power_limit_pct: float | None = Field(default=None, ge=0, le=100)
    trip_vmax_v: float | None = None
    trip_vmin_v: float | None = None
    trip_hzmax_hz: float | None = None
    max_power_w: float | None = None


class HeatPumpConfig(BaseModel):
    on: bool | None = None
    mode: int | None = Field(default=None, ge=0, le=3)
    target_room_c: float | None = None
    target_flow_c: float | None = None
    dhw_setpoint_c: float | None = None
    sg1: bool | None = None
    sg2: bool | None = None
    frost_enabled: bool | None = None
    legionella_enabled: bool | None = None
    min_cycle_s: int | None = Field(default=None, ge=0)


class ConfigRequest(BaseModel):
    solar: SolarConfig | None = None
    heatpump: HeatPumpConfig | None = None


class _State:
    telemetry: dict | None = None
    error: str | None = None


state = _State()


def _home_summary(solar: dict, heatpump: dict | None) -> dict:
    pv = solar["ac_power_w"]
    house = solar["load_w"]
    hp_w = heatpump["elec_w"] if heatpump else 0.0
    total = house + hp_w
    return {
        "pv_w": pv,
        "house_load_w": round(house, 1),
        "heatpump_w": round(hp_w, 1),
        "total_load_w": round(total, 1),
        "export_w": round(max(0.0, pv - total), 1),
        "self_consumption_w": round(min(pv, total), 1),
    }


async def _run_hems(links: dict[str, DeviceLink], solar: dict, heatpump: dict) -> None:
    """Drive the heat pump's SG Ready from PV surplus — unless something external
    (an attacker, or a manual blocked/ordered) has taken SG over, in which case back off."""
    if not config.HEMS_ENABLE:
        return
    current = heatpump["sg_state"]
    # Only manage the states HEMS owns; never stomp an externally-set blocked/ordered.
    if current not in (hp.SG_NORMAL, hp.SG_ENCOURAGED):
        return
    surplus = solar["ac_power_w"] - solar["load_w"]
    desired = hp.SG_ENCOURAGED if surplus > config.HEMS_SURPLUS_W else hp.SG_NORMAL
    if desired != current:
        link = links["heatpump"]
        await link.write_raw("SG1", 0)
        await link.write_raw("SG2", 1 if desired == hp.SG_ENCOURAGED else 0)
        log.info("HEMS: PV surplus %.0f W -> SG Ready %s", surplus, hp.SG_NAMES[desired])


async def _poll_loop(links: dict[str, DeviceLink]) -> None:
    while True:
        try:
            solar_store = await links["solar"].read_store()
            solar = decode_solar(solar_store)
            heatpump = None
            try:
                heatpump = decode_heatpump(await links["heatpump"].read_store())
                await _run_hems(links, solar, heatpump)
            except Exception as exc:  # noqa: BLE001 - heat pump optional / may be down
                log.warning("heat pump poll failed: %s", exc)
            state.telemetry = {
                "solar": solar,
                "heatpump": heatpump,
                "home": _home_summary(solar, heatpump),
            }
            state.error = None
        except Exception as exc:  # noqa: BLE001 - surface any link problem to the HMI
            state.error = str(exc)
            log.warning("poll failed: %s", exc)
        await asyncio.sleep(config.GATEWAY_POLL_S)


@asynccontextmanager
async def lifespan(app: FastAPI):
    links = {
        "solar": DeviceLink(config.PLC_HOST, config.PLC_PORT, config.PLC_UNIT_ID, solar_reg),
        "heatpump": DeviceLink(
            config.HEATPUMP_HOST, config.HEATPUMP_PORT, config.HEATPUMP_UNIT_ID, hp
        ),
    }
    app.state.links = links
    task = asyncio.create_task(_poll_loop(links))
    log.info(
        "gateway polling solar@%s:%d and heatpump@%s:%d",
        config.PLC_HOST,
        config.PLC_PORT,
        config.HEATPUMP_HOST,
        config.HEATPUMP_PORT,
    )
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        for link in links.values():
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


async def _apply_solar(link: DeviceLink, u: SolarConfig) -> list[str]:
    applied: list[str] = []
    if u.connected is not None:
        await link.write_raw("Ctl_Conn", 1 if u.connected else 0)
        applied.append("connected")
    if u.power_limit_enabled is not None:
        await link.write_raw("Ctl_WMaxLim_Ena", 1 if u.power_limit_enabled else 0)
        applied.append("power_limit_enabled")
    if u.power_limit_pct is not None:
        await link.write_scaled("Ctl_WMaxLimPct", u.power_limit_pct)
        applied.append("power_limit_pct")
    if u.trip_vmax_v is not None:
        await link.write_scaled("Set_VMax", u.trip_vmax_v)
        applied.append("trip_vmax_v")
    if u.trip_vmin_v is not None:
        await link.write_scaled("Set_VMin", u.trip_vmin_v)
        applied.append("trip_vmin_v")
    if u.trip_hzmax_hz is not None:
        await link.write_scaled("Set_HzMax", u.trip_hzmax_hz)
        applied.append("trip_hzmax_hz")
    if u.max_power_w is not None:
        await link.write_scaled("Set_WMax", u.max_power_w)
        applied.append("max_power_w")
    return applied


async def _apply_heatpump(link: DeviceLink, u: HeatPumpConfig) -> list[str]:
    applied: list[str] = []
    if u.on is not None:
        await link.write_raw("OnOff", 1 if u.on else 0)
        applied.append("on")
    if u.mode is not None:
        await link.write_raw("OpMode", u.mode)
        applied.append("mode")
    if u.target_room_c is not None:
        await link.write_scaled("Set_Room", u.target_room_c)
        applied.append("target_room_c")
    if u.target_flow_c is not None:
        await link.write_scaled("Set_Flow", u.target_flow_c)
        applied.append("target_flow_c")
    if u.dhw_setpoint_c is not None:
        await link.write_scaled("Set_DHW", u.dhw_setpoint_c)
        applied.append("dhw_setpoint_c")
    if u.sg1 is not None:
        await link.write_raw("SG1", 1 if u.sg1 else 0)
        applied.append("sg1")
    if u.sg2 is not None:
        await link.write_raw("SG2", 1 if u.sg2 else 0)
        applied.append("sg2")
    if u.frost_enabled is not None:
        await link.write_raw("Frost_Ena", 1 if u.frost_enabled else 0)
        applied.append("frost_enabled")
    if u.legionella_enabled is not None:
        await link.write_raw("Legion_Ena", 1 if u.legionella_enabled else 0)
        applied.append("legionella_enabled")
    if u.min_cycle_s is not None:
        await link.write_raw("MinCycle_s", u.min_cycle_s)
        applied.append("min_cycle_s")
    return applied


@app.post("/config")
async def set_config(req: ConfigRequest) -> dict:
    links: dict[str, DeviceLink] = app.state.links
    applied: dict[str, list[str]] = {}
    try:
        if req.solar is not None:
            applied["solar"] = await _apply_solar(links["solar"], req.solar)
        if req.heatpump is not None:
            applied["heatpump"] = await _apply_heatpump(links["heatpump"], req.heatpump)
    except OSError as exc:
        raise HTTPException(502, f"Modbus write failed: {exc}") from exc
    return {"applied": applied}
