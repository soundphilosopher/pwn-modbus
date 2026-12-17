"""An in-memory SunSpec register store.

A flat array of 16-bit registers plus name-based get/set that encode and decode
through the register map. The PLC server and its simulation share one of these; the
pymodbus datablock is a thin bridge over :meth:`SunSpecStore.read` /
:meth:`SunSpecStore.write`.

This is deliberately *not* pymodbus-aware so it stays easy to test.
"""

from __future__ import annotations

from . import codec
from .registers import POINTS, POINTS_LIST, TOTAL_REGS, Point, StringPoint


class SunSpecStore:
    def __init__(self) -> None:
        self.regs: list[int] = [0] * TOTAL_REGS
        self._seed_defaults()

    def _seed_defaults(self) -> None:
        for p in POINTS_LIST:
            if isinstance(p, StringPoint):
                self.set_string(p.name, p.default)
            elif p.default:
                self.set_point(p.name, p.default)

    # --- raw register-window access (used by the Modbus datablock bridge) ------

    def read(self, address: int, count: int) -> list[int]:
        return self.regs[address : address + count]

    def write(self, address: int, values: list[int]) -> None:
        for i, v in enumerate(values):
            if 0 <= address + i < len(self.regs):
                self.regs[address + i] = v & 0xFFFF

    # --- point access ---------------------------------------------------------

    def set_point(self, name: str, value: int) -> None:
        p = POINTS[name]
        assert isinstance(p, Point)
        words = p.encode(value)
        for i, w in enumerate(words):
            self.regs[p.offset + i] = w & 0xFFFF

    def get_point(self, name: str) -> int:
        p = POINTS[name]
        assert isinstance(p, Point)
        return p.decode(self.regs[p.offset : p.offset + p.width])

    def set_string(self, name: str, value: str) -> None:
        p = POINTS[name]
        words = codec.encode_string(value, p.width)
        for i, w in enumerate(words):
            self.regs[p.offset + i] = w & 0xFFFF

    def get_string(self, name: str) -> str:
        p = POINTS[name]
        return codec.decode_string(self.regs[p.offset : p.offset + p.width])

    # --- scaled (engineering-unit) access -------------------------------------

    def get_scaled(self, name: str) -> float:
        p = POINTS[name]
        assert isinstance(p, Point)
        raw = self.get_point(name)
        if p.sf:
            return codec.apply_sf(raw, self.get_point(p.sf))
        return float(raw)

    def set_scaled(self, name: str, value: float) -> None:
        p = POINTS[name]
        assert isinstance(p, Point)
        if p.sf:
            self.set_point(name, codec.to_raw(value, self.get_point(p.sf)))
        else:
            self.set_point(name, round(value))
