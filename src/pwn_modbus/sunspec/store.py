"""In-memory register stores.

``RegisterStore`` is a flat array of 16-bit registers plus name-based get/set that
encode and decode through a register map (any module exposing ``POINTS``,
``POINTS_LIST`` and ``TOTAL_REGS`` built from :mod:`.registers`' ``Point`` types). A
PLC server and its simulation share one; the pymodbus datablock is a thin bridge over
:meth:`RegisterStore.read` / :meth:`RegisterStore.write`.

``SunSpecStore`` is the solar-inverter binding (kept as a name of its own so existing
code and tests are untouched). The heat pump builds a ``RegisterStore`` over its own
register module the same way.

These are deliberately *not* pymodbus-aware so they stay easy to test.
"""

from __future__ import annotations

from types import ModuleType

from . import codec
from . import registers as _sunspec_registers
from .registers import Point, StringPoint


class RegisterStore:
    def __init__(self, regmod: ModuleType) -> None:
        self._reg = regmod
        self.regs: list[int] = [0] * regmod.TOTAL_REGS
        self._seed_defaults()

    def _seed_defaults(self) -> None:
        for p in self._reg.POINTS_LIST:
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
        p = self._reg.POINTS[name]
        assert isinstance(p, Point)
        words = p.encode(value)
        for i, w in enumerate(words):
            self.regs[p.offset + i] = w & 0xFFFF

    def get_point(self, name: str) -> int:
        p = self._reg.POINTS[name]
        assert isinstance(p, Point)
        return p.decode(self.regs[p.offset : p.offset + p.width])

    def set_string(self, name: str, value: str) -> None:
        p = self._reg.POINTS[name]
        words = codec.encode_string(value, p.width)
        for i, w in enumerate(words):
            self.regs[p.offset + i] = w & 0xFFFF

    def get_string(self, name: str) -> str:
        p = self._reg.POINTS[name]
        return codec.decode_string(self.regs[p.offset : p.offset + p.width])

    # --- scaled (engineering-unit) access -------------------------------------

    def get_scaled(self, name: str) -> float:
        p = self._reg.POINTS[name]
        assert isinstance(p, Point)
        raw = self.get_point(name)
        if p.sf:
            return codec.apply_sf(raw, self.get_point(p.sf))
        return float(raw)

    def set_scaled(self, name: str, value: float) -> None:
        p = self._reg.POINTS[name]
        assert isinstance(p, Point)
        if p.sf:
            self.set_point(name, codec.to_raw(value, self.get_point(p.sf)))
        else:
            self.set_point(name, round(value))


class SunSpecStore(RegisterStore):
    """A register store bound to the SunSpec solar-inverter map."""

    def __init__(self) -> None:
        super().__init__(_sunspec_registers)
