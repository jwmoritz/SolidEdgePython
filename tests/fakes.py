"""Minimal stand-ins for Solid Edge COM objects, for tests that need no Solid Edge."""

from __future__ import annotations

from typing import Any


class FakeCollection:
    """1-based collection with ``Count`` and ``Item``, like Solid Edge's."""

    def __init__(self, items: list[Any] | None = None) -> None:
        self.items = list(items or [])

    @property
    def Count(self) -> int:  # noqa: N802 - COM naming
        return len(self.items)

    def Item(self, index: int) -> Any:  # noqa: N802
        return self.items[index - 1]


class FakeProperty:
    def __init__(self, name: str, value: Any, owner: FakePropertySet) -> None:
        self.Name = name
        self.Value = value
        self._owner = owner

    def Delete(self) -> None:  # noqa: N802
        self._owner.items.remove(self)


class FakePropertySet(FakeCollection):
    def __init__(self, name: str, values: dict[str, Any] | None = None) -> None:
        super().__init__()
        self.Name = name
        self.saved = False
        for key, value in (values or {}).items():
            self.Add(key, value)

    def Add(self, name: str, value: Any) -> FakeProperty:  # noqa: N802
        prop = FakeProperty(name, value, self)
        self.items.append(prop)
        return prop

    def Save(self) -> None:  # noqa: N802
        self.saved = True


class FakeProperties(FakeCollection):
    def Item(self, index: Any) -> Any:  # noqa: N802
        if isinstance(index, str):
            for item in self.items:
                if item.Name == index:
                    return item
            raise LookupError(index)
        return super().Item(index)

    def Save(self) -> None:  # noqa: N802
        pass


class FakeVariable:
    def __init__(self, name: str, value: float, formula: str = "") -> None:
        self.Name = name
        self.Value = value
        self.Formula = formula


class Recorder:
    """Records every method call made on it; attributes are created on demand."""

    def __init__(self, name: str = "obj", returns: dict[str, Any] | None = None) -> None:
        self._name = name
        self._returns = returns or {}
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def __getattr__(self, attr: str) -> Any:
        if attr.startswith("_"):
            raise AttributeError(attr)

        def method(*args: Any) -> Any:
            self.calls.append((attr, args))
            value = self._returns.get(attr)
            return value(*args) if callable(value) else value

        return method
