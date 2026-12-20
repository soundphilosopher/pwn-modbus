"""The ICS gateway's REST API.

Polls the simulated PLCs (solar inverter, heat pump, grid meter) over Modbus, caches the
decoded telemetry with a combined home-energy summary, and exposes it as JSON. Config
POSTs are routed to the right device and translated into Modbus writes. The gateway also
runs the home-energy manager (HEMS): when there is PV surplus — read from the grid meter —
it nudges the heat pump into SG Ready "encouraged" so the surplus is stored as hot water.

Because the HEMS trusts the meter, a falsified meter reading steers the automation. The
gateway cross-checks the meter against the inverter and flags gross divergence, so the lie
is at least *observable* even though the naive HEMS still acts on it.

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
from ..evcharger import registers as evse_reg
from ..heatpump import registers as hp
from ..meter import registers as meter_reg
from ..mvhr import registers as mvhr_reg
from ..sunspec import registers as solar_reg
from ..ups import registers as ups_reg
from ..vfd import registers as vfd_reg
from .modbus_client import (
    DeviceLink,
    decode_evcharger,
    decode_heatpump,
    decode_meter,
    decode_mvhr,
    decode_solar,
    decode_ups,
    decode_vfd,
)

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


class MeterConfig(BaseModel):
    ct_ratio: float | None = Field(default=None, ge=0, le=60)


class MvhrConfig(BaseModel):
    on: bool | None = None
    mode: int | None = Field(default=None, ge=0, le=3)
    fan_level: int | None = Field(default=None, ge=0, le=255)
    co2_setpoint_ppm: int | None = Field(default=None, ge=400, le=5000)
    bypass_enabled: bool | None = None
    frost_enabled: bool | None = None


class VfdConfig(BaseModel):
    run: bool | None = None
    mode: int | None = Field(default=None, ge=0, le=1)
    freq_setpoint_hz: float | None = Field(default=None, ge=0, le=120)
    pressure_setpoint_bar: float | None = Field(default=None, ge=0, le=16)
    freq_max_hz: float | None = Field(default=None, ge=0, le=120)
    min_run_s: int | None = Field(default=None, ge=0)


class UpsConfig(BaseModel):
    output_enabled: bool | None = None
    alarm_enabled: bool | None = None
    charger_enabled: bool | None = None
    self_test: bool | None = None
    low_batt_threshold_pct: int | None = Field(default=None, ge=0, le=100)


class EvChargerConfig(BaseModel):
    charge_enabled: bool | None = None
    current_limit_a: float | None = Field(default=None, ge=0, le=80)
    hw_max_a: float | None = Field(default=None, ge=0, le=80)
    phase_mode: int | None = Field(default=None, ge=1, le=3)
    dlm_enabled: bool | None = None


class ConfigRequest(BaseModel):
    solar: SolarConfig | None = None
    heatpump: HeatPumpConfig | None = None
    meter: MeterConfig | None = None
    mvhr: MvhrConfig | None = None
    vfd: VfdConfig | None = None
    ups: UpsConfig | None = None
    evcharger: EvChargerConfig | None = None


class _State:
    telemetry: dict | None = None
    error: str | None = None


state = _State()


def _home_summary(solar: dict, heatpump: dict | None, meter: dict | None) -> dict:
    pv = solar["ac_power_w"]
    house = solar["load_w"]
    hp_w = heatpump["elec_w"] if heatpump else 0.0
    total = house + hp_w
    expected_export = max(0.0, pv - total)

    summary = {
        "pv_w": pv,
        "house_load_w": round(house, 1),
        "heatpump_w": round(hp_w, 1),
        "total_load_w": round(total, 1),
        "export_w": round(expected_export, 1),
        "self_consumption_w": round(min(pv, total), 1),
    }
    if meter is not None:
        summary["grid_import_w"] = meter["import_w"]
        summary["grid_export_w"] = meter["export_w"]
        # Cross-check the meter against our own estimate from the inverter + loads. A large
        # divergence means the meter is lying (or miscalibrated) — a defender could act on
        # this; the naive HEMS below does not.
        diverge = abs(meter["export_w"] - expected_export)
        tol = max(800.0, 0.4 * max(meter["export_w"], expected_export))
        summary["meter_plausible"] = diverge <= tol
    return summary


def _surplus_w(solar: dict, meter: dict | None) -> float:
    """What the HEMS believes the PV surplus is. It trusts the grid meter when present
    (export = negative grid power), falling back to the inverter's own view otherwise."""
    if meter is not None:
        return meter["export_w"]
    return solar["ac_power_w"] - solar["load_w"]


async def _run_hems(links: dict[str, DeviceLink], heatpump: dict, surplus: float) -> None:
    """Drive the heat pump's SG Ready from PV surplus — unless something external
    (an attacker, or a manual blocked/ordered) has taken SG over, in which case back off."""
    if not config.HEMS_ENABLE:
        return
    current = heatpump["sg_state"]
    # Only manage the states HEMS owns; never stomp an externally-set blocked/ordered.
    if current not in (hp.SG_NORMAL, hp.SG_ENCOURAGED):
        return
    desired = hp.SG_ENCOURAGED if surplus > config.HEMS_SURPLUS_W else hp.SG_NORMAL
    if desired != current:
        link = links["heatpump"]
        await link.write_raw("SG1", 0)
        await link.write_raw("SG2", 1 if desired == hp.SG_ENCOURAGED else 0)
        log.info("HEMS: surplus %.0f W -> SG Ready %s", surplus, hp.SG_NAMES[desired])


async def _poll_loop(links: dict[str, DeviceLink]) -> None:
    while True:
        try:
            solar = decode_solar(await links["solar"].read_store())

            meter = None
            try:
                meter = decode_meter(await links["meter"].read_store())
            except Exception as exc:  # noqa: BLE001 - meter optional / may be down
                log.warning("meter poll failed: %s", exc)

            heatpump = None
            try:
                heatpump = decode_heatpump(await links["heatpump"].read_store())
                await _run_hems(links, heatpump, _surplus_w(solar, meter))
            except Exception as exc:  # noqa: BLE001 - heat pump optional / may be down
                log.warning("heat pump poll failed: %s", exc)

            mvhr = None
            try:
                mvhr = decode_mvhr(await links["mvhr"].read_store())
            except Exception as exc:  # noqa: BLE001 - mvhr optional / may be down
                log.warning("mvhr poll failed: %s", exc)

            vfd = None
            try:
                vfd = decode_vfd(await links["vfd"].read_store())
            except Exception as exc:  # noqa: BLE001 - vfd optional / may be down
                log.warning("vfd poll failed: %s", exc)

            ups = None
            try:
                ups = decode_ups(await links["ups"].read_store())
            except Exception as exc:  # noqa: BLE001 - ups optional / may be down
                log.warning("ups poll failed: %s", exc)

            evcharger = None
            try:
                evcharger = decode_evcharger(await links["evcharger"].read_store())
            except Exception as exc:  # noqa: BLE001 - ev charger optional / may be down
                log.warning("ev charger poll failed: %s", exc)

            state.telemetry = {
                "solar": solar,
                "heatpump": heatpump,
                "meter": meter,
                "mvhr": mvhr,
                "vfd": vfd,
                "ups": ups,
                "evcharger": evcharger,
                "home": _home_summary(solar, heatpump, meter),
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
        "meter": DeviceLink(config.METER_HOST, config.METER_PORT, config.METER_UNIT_ID, meter_reg),
        "mvhr": DeviceLink(config.MVHR_HOST, config.MVHR_PORT, config.MVHR_UNIT_ID, mvhr_reg),
        "vfd": DeviceLink(config.VFD_HOST, config.VFD_PORT, config.VFD_UNIT_ID, vfd_reg),
        "ups": DeviceLink(config.UPS_HOST, config.UPS_PORT, config.UPS_UNIT_ID, ups_reg),
        "evcharger": DeviceLink(
            config.EVCHARGER_HOST, config.EVCHARGER_PORT, config.EVCHARGER_UNIT_ID, evse_reg
        ),
    }
    app.state.links = links
    task = asyncio.create_task(_poll_loop(links))
    log.info(
        "gateway polling solar@%s:%d, heatpump@%s:%d, meter@%s:%d, mvhr@%s:%d, "
        "vfd@%s:%d, ups@%s:%d, evcharger@%s:%d",
        config.PLC_HOST,
        config.PLC_PORT,
        config.HEATPUMP_HOST,
        config.HEATPUMP_PORT,
        config.METER_HOST,
        config.METER_PORT,
        config.MVHR_HOST,
        config.MVHR_PORT,
        config.VFD_HOST,
        config.VFD_PORT,
        config.UPS_HOST,
        config.UPS_PORT,
        config.EVCHARGER_HOST,
        config.EVCHARGER_PORT,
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


async def _apply_meter(link: DeviceLink, u: MeterConfig) -> list[str]:
    applied: list[str] = []
    if u.ct_ratio is not None:
        await link.write_scaled("CT_Ratio", u.ct_ratio)
        applied.append("ct_ratio")
    return applied


async def _apply_mvhr(link: DeviceLink, u: MvhrConfig) -> list[str]:
    applied: list[str] = []
    if u.on is not None:
        await link.write_raw("OnOff", 1 if u.on else 0)
        applied.append("on")
    if u.mode is not None:
        await link.write_raw("Mode", u.mode)
        applied.append("mode")
    if u.fan_level is not None:
        await link.write_raw("FanLevel", u.fan_level)
        applied.append("fan_level")
    if u.co2_setpoint_ppm is not None:
        await link.write_raw("Set_CO2", u.co2_setpoint_ppm)
        applied.append("co2_setpoint_ppm")
    if u.bypass_enabled is not None:
        await link.write_raw("Bypass_Ena", 1 if u.bypass_enabled else 0)
        applied.append("bypass_enabled")
    if u.frost_enabled is not None:
        await link.write_raw("Frost_Ena", 1 if u.frost_enabled else 0)
        applied.append("frost_enabled")
    return applied


async def _apply_vfd(link: DeviceLink, u: VfdConfig) -> list[str]:
    applied: list[str] = []
    if u.run is not None:
        await link.write_raw("RunStop", 1 if u.run else 0)
        applied.append("run")
    if u.mode is not None:
        await link.write_raw("Mode", u.mode)
        applied.append("mode")
    if u.freq_setpoint_hz is not None:
        await link.write_scaled("Freq_Set", u.freq_setpoint_hz)
        applied.append("freq_setpoint_hz")
    if u.pressure_setpoint_bar is not None:
        await link.write_scaled("Pressure_Set", u.pressure_setpoint_bar)
        applied.append("pressure_setpoint_bar")
    if u.freq_max_hz is not None:
        await link.write_scaled("Freq_Max", u.freq_max_hz)
        applied.append("freq_max_hz")
    if u.min_run_s is not None:
        await link.write_raw("MinRun_s", u.min_run_s)
        applied.append("min_run_s")
    return applied


async def _apply_ups(link: DeviceLink, u: UpsConfig) -> list[str]:
    applied: list[str] = []
    if u.output_enabled is not None:
        await link.write_raw("Output_Ena", 1 if u.output_enabled else 0)
        applied.append("output_enabled")
    if u.alarm_enabled is not None:
        await link.write_raw("Alarm_Ena", 1 if u.alarm_enabled else 0)
        applied.append("alarm_enabled")
    if u.charger_enabled is not None:
        await link.write_raw("Charger_Ena", 1 if u.charger_enabled else 0)
        applied.append("charger_enabled")
    if u.self_test is not None:
        await link.write_raw("SelfTest", 1 if u.self_test else 0)
        applied.append("self_test")
    if u.low_batt_threshold_pct is not None:
        await link.write_raw("LowBatt_Thr", u.low_batt_threshold_pct)
        applied.append("low_batt_threshold_pct")
    return applied


async def _apply_evcharger(link: DeviceLink, u: EvChargerConfig) -> list[str]:
    applied: list[str] = []
    if u.charge_enabled is not None:
        await link.write_raw("ChargeEnable", 1 if u.charge_enabled else 0)
        applied.append("charge_enabled")
    if u.current_limit_a is not None:
        await link.write_scaled("Cur_Set", u.current_limit_a)
        applied.append("current_limit_a")
    if u.hw_max_a is not None:
        await link.write_scaled("Cur_HwMax", u.hw_max_a)
        applied.append("hw_max_a")
    if u.phase_mode is not None:
        await link.write_raw("PhaseMode", u.phase_mode)
        applied.append("phase_mode")
    if u.dlm_enabled is not None:
        await link.write_raw("DLM_Ena", 1 if u.dlm_enabled else 0)
        applied.append("dlm_enabled")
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
        if req.meter is not None:
            applied["meter"] = await _apply_meter(links["meter"], req.meter)
        if req.mvhr is not None:
            applied["mvhr"] = await _apply_mvhr(links["mvhr"], req.mvhr)
        if req.vfd is not None:
            applied["vfd"] = await _apply_vfd(links["vfd"], req.vfd)
        if req.ups is not None:
            applied["ups"] = await _apply_ups(links["ups"], req.ups)
        if req.evcharger is not None:
            applied["evcharger"] = await _apply_evcharger(links["evcharger"], req.evcharger)
    except OSError as exc:
        raise HTTPException(502, f"Modbus write failed: {exc}") from exc
    return {"applied": applied}
