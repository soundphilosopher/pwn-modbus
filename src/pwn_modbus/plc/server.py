"""The solar-inverter PLC: a Modbus/TCP server fronting the SunSpec register store."""

from __future__ import annotations

import logging

from .. import config
from ..modbus_server import serve
from ..sunspec.store import SunSpecStore
from .simulation import Simulation

log = logging.getLogger("pwn_modbus.plc")


async def run() -> None:
    store = SunSpecStore()
    sim = Simulation(store)
    log.info(
        "PLC starting: SunSpec inverter '%s' on %s:%d (unit %d)",
        store.get_string("C_Md"),
        config.PLC_BIND,
        config.PLC_PORT,
        config.PLC_UNIT_ID,
    )
    await serve(
        store,
        sim,
        bind=config.PLC_BIND,
        port=config.PLC_PORT,
        unit=config.PLC_UNIT_ID,
        tick_s=config.SIM_TICK_S,
        name="solar-inverter",
    )
