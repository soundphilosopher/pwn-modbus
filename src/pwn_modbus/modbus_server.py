"""Shared Modbus/TCP server plumbing for the simulated devices.

A custom pymodbus datablock bridges reads/writes straight onto a live
:class:`~pwn_modbus.sunspec.store.RegisterStore`, so a device's simulation and the
Modbus wire see the same registers. Both the solar inverter and the heat pump use this.

There is, by design, **no authentication and no access control** — any client that can
open a TCP connection can read every register and write every writable one. That is the
property this project exists to demonstrate; it is faithful to how Modbus/TCP works.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Protocol

from pymodbus.datastore import (
    ModbusSequentialDataBlock,
    ModbusServerContext,
    ModbusSlaveContext,
)
from pymodbus.server import StartAsyncTcpServer

from .sunspec.store import RegisterStore

log = logging.getLogger("pwn_modbus.server")


class _Sim(Protocol):
    def tick(self) -> None: ...


class StoreDataBlock(ModbusSequentialDataBlock):
    """A pymodbus datablock whose storage *is* the live register store.

    pymodbus's slave context adds 1 to every PDU address before calling the block, so a
    block address of ``1`` is wire address ``0`` is store offset ``0`` (register 40001).
    We subtract that 1 back off in each accessor.
    """

    def __init__(self, store: RegisterStore, name: str = "device") -> None:
        self.store = store
        self._name = name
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
        log.info(
            "[%s] WRITE registers %d..%d <- %s (no auth!)",
            self._name,
            off,
            off + len(values) - 1,
            values,
        )
        self.store.write(off, values)


def build_context(store: RegisterStore, unit_id: int, name: str = "device") -> ModbusServerContext:
    block = StoreDataBlock(store, name)
    device = ModbusSlaveContext(hr=block, ir=block)
    return ModbusServerContext(slaves={unit_id: device}, single=False)


async def serve(
    store: RegisterStore,
    sim: _Sim,
    *,
    bind: str,
    port: int,
    unit: int,
    tick_s: float,
    name: str,
) -> None:
    context = build_context(store, unit, name)

    async def _sim_loop() -> None:
        while True:
            sim.tick()
            await asyncio.sleep(tick_s)

    log.warning(
        "[%s] Modbus/TCP on %s:%d has NO authentication — anyone who reaches it owns the device.",
        name,
        bind,
        port,
    )
    await asyncio.gather(
        _sim_loop(),
        StartAsyncTcpServer(context=context, address=(bind, port)),
    )
