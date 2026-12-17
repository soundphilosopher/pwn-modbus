"""Gateway-side Modbus client: poll the PLC and decode SunSpec into clean units.

This is the "ICS" translation layer. The HMI never speaks Modbus; it speaks JSON to
the gateway, and the gateway speaks SunSpec/Modbus to the PLC. Decoding reuses the
exact same register map and codec the PLC uses, so scale factors etc. stay consistent.
"""

from __future__ import annotations

import logging

from pymodbus.client import AsyncModbusTcpClient

from ..sunspec import registers as reg
from ..sunspec.store import SunSpecStore

log = logging.getLogger("pwn_modbus.gateway")

_MAX_PER_READ = 100  # Modbus caps a single read at 125 registers; stay well under.


class PLCLink:
    def __init__(self, host: str, port: int, unit: int) -> None:
        self.host, self.port, self.unit = host, port, unit
        self._client: AsyncModbusTcpClient | None = None

    async def _ensure(self) -> AsyncModbusTcpClient:
        if self._client is None or not self._client.connected:
            self._client = AsyncModbusTcpClient(self.host, port=self.port)
            await self._client.connect()
        return self._client

    async def read_store(self) -> SunSpecStore:
        """Read the whole register map into a fresh store for decoding."""
        client = await self._ensure()
        store = SunSpecStore()
        addr = 0
        while addr < reg.TOTAL_REGS:
            count = min(_MAX_PER_READ, reg.TOTAL_REGS - addr)
            rr = await client.read_holding_registers(addr, count=count, slave=self.unit)
            if rr.isError():
                raise OSError(f"Modbus read error at {addr}: {rr}")
            store.write(addr, list(rr.registers))
            addr += count
        return store

    async def write_scaled(self, name: str, value: float) -> None:
        """Write an engineering value to a point, encoding via its scale factor."""
        store = await self.read_store()  # need current scale factors to encode
        store.set_scaled(name, value)
        p = reg.POINTS[name]
        raw = store.read(p.offset, p.width)
        await self._write_raw(p.offset, raw)

    async def write_raw(self, name: str, value: int) -> None:
        p = reg.POINTS[name]
        tmp = SunSpecStore()
        tmp.set_point(name, value)
        await self._write_raw(p.offset, tmp.read(p.offset, p.width))

    async def _write_raw(self, offset: int, words: list[int]) -> None:
        client = await self._ensure()
        if len(words) == 1:
            rr = await client.write_register(offset, words[0], slave=self.unit)
        else:
            rr = await client.write_registers(offset, words, slave=self.unit)
        if rr.isError():
            raise OSError(f"Modbus write error at {offset}: {rr}")

    def close(self) -> None:
        if self._client is not None:
            self._client.close()


def decode_telemetry(store: SunSpecStore) -> dict:
    """Project the SunSpec store into the HMI's flat telemetry view."""
    ac = store.get_scaled("I_W")
    pv = store.get_scaled("I_DCW")
    state = store.get_point("I_St")
    return {
        "manufacturer": store.get_string("C_Mn"),
        "model": store.get_string("C_Md"),
        "serial": store.get_string("C_SN"),
        "firmware": store.get_string("C_Vr"),
        "ac_power_w": round(ac, 1),
        "pv_dc_w": round(pv, 1),
        "load_w": round(store.get_scaled("Me_W"), 1),
        "exported_w": round(store.get_scaled("Me_Exported"), 1),
        "voltage_v": round(store.get_scaled("I_PhVphA"), 1),
        "freq_hz": round(store.get_scaled("I_Hz"), 2),
        "temp_c": round(store.get_scaled("I_TmpCab"), 1),
        "energy_wh": store.get_point("I_WH"),
        "state": state,
        "state_name": reg.ST_NAMES.get(state, f"? ({state})"),
        "connected": store.get_point("Ctl_Conn") == 1,
        "power_limit_enabled": store.get_point("Ctl_WMaxLim_Ena") == 1,
        "power_limit_pct": round(store.get_scaled("Ctl_WMaxLimPct"), 1),
        "trip_vmax_v": round(store.get_scaled("Set_VMax"), 1),
        "trip_vmin_v": round(store.get_scaled("Set_VMin"), 1),
        "trip_hzmax_hz": round(store.get_scaled("Set_HzMax"), 2),
        "max_power_w": round(store.get_scaled("Set_WMax"), 0),
    }
