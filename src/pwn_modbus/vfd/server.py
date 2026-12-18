"""The VFD pump PLC: a Modbus/TCP server fronting its register store."""

from __future__ import annotations

import logging

from .. import config
from ..modbus_server import serve
from ..sunspec.store import RegisterStore
from . import registers
from .simulation import Simulation

log = logging.getLogger("pwn_modbus.vfd")


async def run() -> None:
    store = RegisterStore(registers)
    sim = Simulation(store)
    log.info(
        "VFD pump starting: '%s' on %s:%d (unit %d)",
        store.get_string("Md"),
        config.VFD_BIND,
        config.VFD_PORT,
        config.VFD_UNIT_ID,
    )
    await serve(
        store,
        sim,
        bind=config.VFD_BIND,
        port=config.VFD_PORT,
        unit=config.VFD_UNIT_ID,
        tick_s=config.SIM_TICK_S,
        name="vfd-pump",
    )
