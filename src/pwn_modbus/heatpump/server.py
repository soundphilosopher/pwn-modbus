"""The heat-pump PLC: a Modbus/TCP server fronting its register store."""

from __future__ import annotations

import logging

from .. import config
from ..modbus_server import serve
from ..sunspec.store import RegisterStore
from . import registers
from .simulation import Simulation

log = logging.getLogger("pwn_modbus.heatpump")


async def run() -> None:
    store = RegisterStore(registers)
    sim = Simulation(store)
    log.info(
        "Heat pump starting: '%s' on %s:%d (unit %d)",
        store.get_string("Md"),
        config.HEATPUMP_BIND,
        config.HEATPUMP_PORT,
        config.HEATPUMP_UNIT_ID,
    )
    await serve(
        store,
        sim,
        bind=config.HEATPUMP_BIND,
        port=config.HEATPUMP_PORT,
        unit=config.HEATPUMP_UNIT_ID,
        tick_s=config.SIM_TICK_S,
        name="heat-pump",
    )
