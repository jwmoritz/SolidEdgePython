"""Variable table access (dimensions and user variables)."""

from __future__ import annotations

from typing import Any

from ._com import ComObject, call, iterate
from .exceptions import SolidEdgeError


class Variables(ComObject):
    """A document's variable table (``Document.Variables``).

    Values are in database units (meters, radians). Pass a string to set a
    formula instead, e.g. ``variables["Width"] = "Length / 2"``.
    """

    def _lookup(self, name: str) -> Any:
        try:
            return call(self.com.Translate, name, context=f"Variable {name!r}")
        except SolidEdgeError as exc:
            raise KeyError(name) from exc

    def __getitem__(self, name: str) -> float:
        return call(lambda: self._lookup(name).Value)

    def __setitem__(self, name: str, value: float | str) -> None:
        if isinstance(value, str):
            call(self.com.Edit, name, value, context=f"Editing variable {name!r}")
            return
        var = self._lookup(name)
        try:
            var.Value = float(value)
        except Exception as exc:  # noqa: BLE001
            raise SolidEdgeError(f"Setting variable {name!r}: {exc}") from exc

    def __contains__(self, name: object) -> bool:
        if not isinstance(name, str):
            return False
        try:
            self._lookup(name)
        except KeyError:
            return False
        return True

    def get(self, name: str, default: float | None = None) -> float | None:
        try:
            return self[name]
        except KeyError:
            return default

    def add(self, name: str, formula: float | str) -> Any:
        """Create a user variable. A number is taken in database units."""
        return call(self.com.Add, name, str(formula), context=f"Adding variable {name!r}")

    def formula(self, name: str) -> str:
        return call(lambda: self._lookup(name).Formula)

    def query(self, pattern: str = "*") -> dict[str, float]:
        """Variables whose names match ``pattern`` (``*`` and ``?`` wildcards)."""
        found = call(self.com.Query, pattern, context="Querying variables")
        result: dict[str, float] = {}
        for var in iterate(found):
            name = call(lambda v=var: v.Name)
            try:
                result[name] = call(lambda v=var: v.Value)
            except SolidEdgeError:
                continue
        return result
