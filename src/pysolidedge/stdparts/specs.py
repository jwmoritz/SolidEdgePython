"""Standard part specifications: which part, which size, which length."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import ClassVar

from ..exceptions import InvalidSizeError, UnknownStandardError
from . import tables


def fmt(value: float) -> str:
    """30.0 -> '30', 2.5 -> '2.5'."""
    return f"{value:g}"


@dataclass(frozen=True)
class FastenerSpec:
    """One standard part size. ``length`` is in millimeters."""

    size: str
    length: float | None = None

    standard: ClassVar[str] = ""
    description: ClassVar[str] = ""
    table: ClassVar[dict[str, dict[str, float]]] = {}
    length_series: ClassVar[tuple[float, ...] | None] = None
    threaded: ClassVar[bool] = True

    def __post_init__(self) -> None:
        size = self.size.strip()
        size = size.upper() if size[:1] in "mM" else size
        object.__setattr__(self, "size", size)
        if size not in self.table:
            raise InvalidSizeError(
                f"{self.standard_label} has no size {size!r}. "
                f"Valid sizes: {', '.join(self.valid_sizes())}"
            )
        if self.length_series is None:
            if self.length is not None:
                raise InvalidSizeError(f"{self.standard_label} {size} has no length; omit it.")
            return
        if self.length is None:
            raise InvalidSizeError(f"{self.standard_label} {size} needs a length.")
        length = float(self.length)
        object.__setattr__(self, "length", length)
        valid = self.valid_lengths(size)
        if length not in valid:
            raise InvalidSizeError(
                f"{self.standard_label} {size} has no length {fmt(length)}. "
                f"Valid lengths: {', '.join(fmt(v) for v in valid)}"
            )

    # ---------------------------------------------------------------- lookup
    @classmethod
    def valid_sizes(cls) -> tuple[str, ...]:
        return tuple(cls.table)

    @classmethod
    def valid_lengths(cls, size: str) -> tuple[float, ...]:
        if cls.length_series is None:
            return ()
        return tables.lengths(cls.table[size], cls.length_series)

    @property
    def dims(self) -> dict[str, float]:
        return self.table[self.size]

    @property
    def nominal_diameter(self) -> float:
        return float(self.size.lstrip("M"))

    @property
    def pitch(self) -> float | None:
        return tables.PITCH[self.size] if self.threaded else None

    # ----------------------------------------------------------------- names
    @property
    def label(self) -> str:
        return self.size if self.length is None else f"{self.size}x{fmt(self.length)}"

    @property
    def stem(self) -> str:
        return f"{self.standard}_{self.label}"

    @property
    def standard_label(self) -> str:
        return f"{self.standard[:3]} {self.standard[3:]}"

    @property
    def title(self) -> str:
        return f"{self.description} {self.standard_label} {self.label}"


class ISO4762(FastenerSpec):
    standard = "ISO4762"
    description = "Socket head cap screw"
    table = tables.ISO4762
    length_series = tables.SCREW_LENGTHS


class ISO4017(FastenerSpec):
    standard = "ISO4017"
    description = "Hex head screw"
    table = tables.ISO4017
    length_series = tables.SCREW_LENGTHS


class ISO4026(FastenerSpec):
    standard = "ISO4026"
    description = "Set screw flat point"
    table = tables.ISO4026
    length_series = tables.SCREW_LENGTHS


class ISO4032(FastenerSpec):
    standard = "ISO4032"
    description = "Hex nut"
    table = tables.ISO4032


class ISO7089(FastenerSpec):
    standard = "ISO7089"
    description = "Plain washer"
    table = tables.ISO7089
    threaded = False


class ISO8734(FastenerSpec):
    standard = "ISO8734"
    description = "Dowel pin"
    table = tables.ISO8734
    length_series = tables.PIN_LENGTHS
    threaded = False


class ISO1234(FastenerSpec):
    standard = "ISO1234"
    description = "Split pin"
    table = tables.ISO1234
    length_series = tables.COTTER_LENGTHS
    threaded = False


# The class bodies above assign plain class attributes; dataclass(frozen=True)
# on the base gives every subclass the same __init__/__eq__/__hash__.
REGISTRY: dict[str, type[FastenerSpec]] = {
    cls.standard: cls for cls in (ISO4762, ISO4017, ISO4026, ISO4032, ISO7089, ISO8734, ISO1234)
}

_PATTERN = re.compile(
    r"^\s*ISO\s*(?P<number>\d+)\s+(?P<size>[Mm]?\d+(?:\.\d+)?)"
    r"(?:\s*[xX]\s*(?P<length>\d+(?:\.\d+)?))?\s*$",
    re.IGNORECASE,
)


def parse(text: str) -> FastenerSpec:
    """Read a spec string such as ``"ISO4762 M8x30"`` or ``"ISO4032 M8"``."""
    match = _PATTERN.match(text)
    if match is None:
        raise UnknownStandardError(
            f"Cannot read {text!r}. Expected e.g. 'ISO4762 M8x30'. "
            f"Supported standards: {', '.join(sorted(REGISTRY))}"
        )
    standard = f"ISO{match['number']}"
    cls = REGISTRY.get(standard)
    if cls is None:
        raise UnknownStandardError(
            f"Unknown standard {standard!r}. Supported standards: {', '.join(sorted(REGISTRY))}"
        )
    length = match["length"]
    return cls(match["size"], float(length) if length is not None else None)


def as_spec(spec: str | FastenerSpec) -> FastenerSpec:
    return spec if isinstance(spec, FastenerSpec) else parse(spec)
