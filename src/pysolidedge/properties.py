"""Document file properties (Summary, Project, Custom, ...)."""

from __future__ import annotations

from collections.abc import Iterator, MutableMapping
from typing import Any

from ._com import ComObject, call, iterate
from .exceptions import SolidEdgeError

#: Names of the property sets every Solid Edge document has.
SUMMARY = "SummaryInformation"
EXTENDED_SUMMARY = "ExtendedSummaryInformation"
DOCUMENT_SUMMARY = "DocumentSummaryInformation"
PROJECT = "ProjectInformation"
MECHANICAL = "MechanicalModeling"
CUSTOM = "Custom"


class PropertySet(ComObject, MutableMapping[str, Any]):
    """One property set, used like a ``dict``.

    Setting a key that does not exist adds it. Only the ``Custom`` set accepts
    new names; Solid Edge rejects new names in the built-in sets.
    """

    @property
    def name(self) -> str:
        return call(lambda: self.com.Name)

    def _find(self, key: str) -> Any | None:
        for prop in iterate(self.com):
            if call(lambda p=prop: p.Name) == key:
                return prop
        return None

    def __getitem__(self, key: str) -> Any:
        prop = self._find(key)
        if prop is None:
            raise KeyError(key)
        return call(lambda: prop.Value)

    def __setitem__(self, key: str, value: Any) -> None:
        prop = self._find(key)
        if prop is None:
            call(self.com.Add, key, value, context=f"Adding property {key!r}")
        else:
            try:
                prop.Value = value
            except Exception as exc:  # noqa: BLE001 - re-raised with context
                raise SolidEdgeError(f"Setting property {key!r}: {exc}") from exc

    def __delitem__(self, key: str) -> None:
        prop = self._find(key)
        if prop is None:
            raise KeyError(key)
        call(prop.Delete, context=f"Deleting property {key!r}")

    def __iter__(self) -> Iterator[str]:
        return iter([call(lambda p=p: p.Name) for p in iterate(self.com)])

    def __len__(self) -> int:
        return call(lambda: self.com.Count)

    def save(self) -> None:
        call(self.com.Save, context="Saving properties")

    def __repr__(self) -> str:
        return f"<PropertySet {self.name!r}>"


class Properties(ComObject):
    """All property sets of a document (``Document.Properties``)."""

    def __getitem__(self, set_name: str) -> PropertySet:
        return PropertySet(call(self.com.Item, set_name, context=f"Property set {set_name!r}"))

    @property
    def custom(self) -> PropertySet:
        return self[CUSTOM]

    @property
    def summary(self) -> PropertySet:
        return self[SUMMARY]

    @property
    def project(self) -> PropertySet:
        return self[PROJECT]

    def sets(self) -> list[PropertySet]:
        return [PropertySet(s) for s in iterate(self.com)]

    def get(self, name: str, default: Any = None) -> Any:
        """Look ``name`` up in every property set and return the first match."""
        for prop_set in self.sets():
            try:
                return prop_set[name]
            except KeyError:
                continue
        return default

    def to_dict(self) -> dict[str, dict[str, Any]]:
        """All properties as ``{set_name: {prop_name: value}}``."""
        return {s.name: dict(s.items()) for s in self.sets()}

    def save(self) -> None:
        """Write property changes to the document."""
        call(self.com.Save, context="Saving properties")
