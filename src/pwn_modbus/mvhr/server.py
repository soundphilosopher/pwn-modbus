"""The MVHR PLC: a Modbus/TCP server fronting its register store."""

from __future__ import annotations

import logging

from .. import config
from ..modbus_server import serve
from ..sunspec.store import RegisterStore
from . import registers
from .simulation import Simulation

log = logging.getLogger("pwn_modbus.mvhr")


async def run() -> None:
    store = RegisterStore(registers)
    sim = Simulation(store)
    log.info(
        "MVHR starting: '%s' on %s:%d (unit %d)",
        store.get_string("Md"),
        config.MVHR_BIND,
        config.MVHR_PORT,
        config.MVHR_UNIT_ID,
    )
    await serve(
        store,
        sim,
        bind=config.MVHR_BIND,
        port=config.MVHR_PORT,
        unit=config.MVHR_UNIT_ID,
        tick_s=config.SIM_TICK_S,
        name="mvhr",
    )
