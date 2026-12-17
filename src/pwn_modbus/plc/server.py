"""The PLC: a Modbus/TCP server fronting the SunSpec register store.

A custom pymodbus datablock bridges reads/writes straight onto a shared
:class:`SunSpecStore`, so the simulation and the Modbus wire see the same registers.

There is, by design, **no authentication and no access control** — any client that can
open a TCP connection to this port can read every register and write every writable
one. That is exactly the property this project exists to demonstrate; it is faithful
to how Modbus/TCP actually works.
"""

from __future__ import annotations

import asyncio
import logging

from pymodbus.datastore import (
    ModbusSequentialDataBlock,
    ModbusServerContext,
    ModbusSlaveContext,
)
from pymodbus.server import StartAsyncTcpServer

from .. import config
from ..sunspec.store import SunSpecStore
from .simulation import Simulation

log = logging.getLogger("pwn_modbus.plc")


class StoreDataBlock(ModbusSequentialDataBlock):
    """A pymodbus datablock whose storage *is* the live SunSpecStore.

    pymodbus's slave context adds 1 to every PDU address before calling the block, so
    here a block address of ``1`` is wire address ``0`` is store offset ``0`` (SunSpec
    register 40001). We subtract that 1 back off in each accessor.
    """

    def __init__(self, store: SunSpecStore) -> None:
        self.store = store
        # Initialize the base with a snapshot; we override the accessors anyway.
        super().__init__(0, list(store.regs))

    def validate(self, address: int, count: int = 1) -> bool:
        off = address - 1
        return 0 <= off and off + count <= len(self.store.regs)

    def getValues(self, address: int, count: int = 1) -> list[int]:
        return self.store.read(address - 1, count)

    def setValues(self, address: int, values: list[int]) -> None:
        if not isinstance(values, list):
            values = [values]
        off = address - 1
        log.info("WRITE registers %d..%d <- %s (no auth!)", off, off + len(values) - 1, values)
        self.store.write(off, values)


def build_context(store: SunSpecStore) -> ModbusServerContext:
    block = StoreDataBlock(store)
    device = ModbusSlaveContext(hr=block, ir=block)
    return ModbusServerContext(slaves={config.PLC_UNIT_ID: device}, single=False)


async def _simulation_loop(sim: Simulation) -> None:
    while True:
        sim.tick()
        await asyncio.sleep(config.SIM_TICK_S)


async def run() -> None:
    store = SunSpecStore()
    sim = Simulation(store)
    context = build_context(store)

    log.info(
        "PLC starting: SunSpec inverter '%s' on %s:%d (unit %d)",
        store.get_string("C_Md"),
        config.PLC_BIND,
        config.PLC_PORT,
        config.PLC_UNIT_ID,
    )
    log.warning("Modbus/TCP has NO authentication. Anyone who reaches this port owns the inverter.")

    await asyncio.gather(
        _simulation_loop(sim),
        StartAsyncTcpServer(context=context, address=(config.PLC_BIND, config.PLC_PORT)),
    )
