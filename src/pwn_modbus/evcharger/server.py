"""The EV charger PLC: a Modbus/TCP server fronting its register store."""

from __future__ import annotations

import logging

from .. import config
from ..modbus_server import serve
from ..sunspec.store import RegisterStore
from . import registers
from .simulation import Simulation

log = logging.getLogger("pwn_modbus.evcharger")


async def run() -> None:
    store = RegisterStore(registers)
    sim = Simulation(store)
    log.info(
        "EV charger starting: '%s' on %s:%d (unit %d)",
        store.get_string("Md"),
        config.EVCHARGER_BIND,
        config.EVCHARGER_PORT,
        config.EVCHARGER_UNIT_ID,
    )
    await serve(
        store,
        sim,
        bind=config.EVCHARGER_BIND,
        port=config.EVCHARGER_PORT,
        unit=config.EVCHARGER_UNIT_ID,
        tick_s=config.SIM_TICK_S,
        name="ev-charger",
    )
