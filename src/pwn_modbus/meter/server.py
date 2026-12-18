"""The energy-meter PLC: a Modbus/TCP server fronting its register store."""

from __future__ import annotations

import logging

from .. import config
from ..modbus_server import serve
from ..sunspec.store import RegisterStore
from . import registers
from .simulation import Simulation

log = logging.getLogger("pwn_modbus.meter")


async def run() -> None:
    store = RegisterStore(registers)
    sim = Simulation(store)
    log.info(
        "Energy meter starting: '%s' on %s:%d (unit %d)",
        store.get_string("Md"),
        config.METER_BIND,
        config.METER_PORT,
        config.METER_UNIT_ID,
    )
    await serve(
        store,
        sim,
        bind=config.METER_BIND,
        port=config.METER_PORT,
        unit=config.METER_UNIT_ID,
        tick_s=config.SIM_TICK_S,
        name="energy-meter",
    )
