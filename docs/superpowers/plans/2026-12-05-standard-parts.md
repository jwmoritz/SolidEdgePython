# Standard Parts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `pysolidedge.stdparts`: one API that returns or places metric ISO screws, nuts, washers and pins, using the Siemens Standard Parts library when it can and otherwise modeling the part (with a real helical thread) into a per-project `stdparts\` cache.

**Architecture:** Plain-Python dimension tables (`tables.py`) feed frozen spec classes (`specs.py`). A resolver (`StandardParts` in `stdparts/__init__.py`) tries a `LibraryProvider`, then the cached file, then a `BuiltinProvider` whose `builders.py` models each family with the existing `PartDocument` API plus a new `PartDocument.thread()`.

**Tech Stack:** Python ≥ 3.10, pywin32 COM, pytest. Solid Edge 2025 for live tests.

Spec: `docs/superpowers/specs/2026-12-05-standard-parts-design.md`.

## Global Constraints

- Run tests with `python -m pytest`; live tests need `$env:PYSOLIDEDGE_LIVE = "1"` (PowerShell).
- Geometry passed to Solid Edge is in **meters** (`units.mm()`); spec strings, table values and spec `length` are in **millimeters**.
- Angles in the public API are degrees.
- Draw hand-built sketch loops counter-clockwise (`Sketch.polyline` does this automatically).
- Never call `quit()` on an attached Solid Edge session. Live tests use `SolidEdge.launch(visible=False)` and quit only that process.
- Metric ISO coarse thread only, sizes M2, M2.5, M3, M4, M5, M6, M8, M10, M12, M16, M20, M24.
- Part axis = model Z; the top face of every part is on `Plane.TOP` (z = 0) and the part extends toward −Z.
- Cache file names: `<stem>.par` for `BUILDER_VERSION == 1`, `<stem>_v<N>.par` for later versions.
- No new runtime dependencies.
- Table values in `tables.py` are typed in from the ISO standards. Before release the user spot-checks them against the standards (called out in Task 10).

## Before You Start

On the dev machine (checked 2026-12-05), `pysolidedge` is installed in editable mode from **another folder**, `C:\Projects\PythonToSolidEdge`. So `python -m pytest` in this repo imports that folder's code, not this repo's `src\`. Check before Task 1:

```powershell
python -c "import pysolidedge; print(pysolidedge.__file__)"
```

If the path isn't under this repo's `src\pysolidedge`, stop and ask the user which fix they want. Either re-point the install with `pip install -e ".[dev]"` from this repo, or add `pythonpath = ["src"]` under `[tool.pytest.ini_options]` in `pyproject.toml`. Don't change their environment without asking.

## File Structure

| File | Responsibility |
|---|---|
| `src/pysolidedge/exceptions.py` (modify) | `StandardPartError`, `UnknownStandardError`, `InvalidSizeError`, `StandardPartBuildError` |
| `src/pysolidedge/constants.py` (modify) | `FeatureProperty.START/END`, `FRONT_AXIAL_SIGN`, `RIGHT_AXIAL_SIGN` |
| `src/pysolidedge/part.py` (modify) | `PartDocument.thread()` |
| `src/pysolidedge/application.py` (modify) | `SolidEdge.standard_parts()` |
| `src/pysolidedge/__init__.py` (modify) | export the new errors |
| `src/pysolidedge/stdparts/__init__.py` | `StandardParts` resolver; re-exports spec classes |
| `src/pysolidedge/stdparts/tables.py` | ISO dimension tables, no COM |
| `src/pysolidedge/stdparts/specs.py` | spec classes, parsing, validation, stems, titles |
| `src/pysolidedge/stdparts/providers.py` | `Provider` protocol, `LibraryProvider`, `BuiltinProvider` |
| `src/pysolidedge/stdparts/builders.py` | `BUILDER_VERSION`, geometry helpers, one builder per standard |
| `tests/test_stdparts.py` | unit tests (no Solid Edge) |
| `tests/stdparts_expect.py` | analytic volumes for live tests |
| `tests/test_stdparts_live.py` | live tests |
| `README.md`, `CHANGELOG.md` (modify) | docs |

---

### Task 1: Errors and dimension tables

**Files:**
- Modify: `src/pysolidedge/exceptions.py`
- Modify: `src/pysolidedge/__init__.py`
- Create: `src/pysolidedge/stdparts/__init__.py` (empty docstring for now)
- Create: `src/pysolidedge/stdparts/tables.py`
- Test: `tests/test_stdparts.py`

**Interfaces:**
- Produces: `StandardPartError(SolidEdgeError)`, `UnknownStandardError`, `InvalidSizeError`, `StandardPartBuildError(spec, feature, detail="")` with attributes `.spec`, `.feature`.
- Produces (`tables`): `METRIC_SIZES: tuple[str, ...]`, `PITCH: dict[str, float]`, `SCREW_LENGTHS`, `PIN_LENGTHS`, `COTTER_LENGTHS: tuple[float, ...]`, and per-standard dicts `ISO4762`, `ISO4017`, `ISO4026`, `ISO4032`, `ISO7089`, `ISO8734`, `ISO1234: dict[str, dict[str, float]]`, plus `lengths(row, series) -> tuple[float, ...]`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_stdparts.py`:

```python
"""Unit tests for pysolidedge.stdparts (no Solid Edge needed)."""

from __future__ import annotations

import pytest

from pysolidedge.exceptions import (
    InvalidSizeError,
    SolidEdgeError,
    StandardPartBuildError,
    StandardPartError,
    UnknownStandardError,
)
from pysolidedge.stdparts import tables

FASTENER_TABLES = {
    "ISO4762": tables.ISO4762,
    "ISO4017": tables.ISO4017,
    "ISO4026": tables.ISO4026,
    "ISO4032": tables.ISO4032,
    "ISO7089": tables.ISO7089,
}
PIN_TABLES = {"ISO8734": tables.ISO8734, "ISO1234": tables.ISO1234}


# -------------------------------------------------------------------- errors
def test_error_hierarchy() -> None:
    for cls in (UnknownStandardError, InvalidSizeError, StandardPartBuildError):
        assert issubclass(cls, StandardPartError)
    assert issubclass(StandardPartError, SolidEdgeError)


def test_build_error_names_spec_and_feature() -> None:
    class Spec:
        title = "Hex nut ISO 4032 M8"

    err = StandardPartBuildError(Spec(), "thread", "profile not closed")
    assert err.feature == "thread"
    assert str(err) == "Building Hex nut ISO 4032 M8 failed at thread: profile not closed"


# -------------------------------------------------------------------- tables
def test_metric_tables_cover_every_size() -> None:
    assert tables.METRIC_SIZES == (
        "M2", "M2.5", "M3", "M4", "M5", "M6", "M8", "M10", "M12", "M16", "M20", "M24",
    )
    assert set(tables.PITCH) == set(tables.METRIC_SIZES)
    for name, table in FASTENER_TABLES.items():
        assert tuple(table) == tables.METRIC_SIZES, name


@pytest.mark.parametrize("name", [*FASTENER_TABLES, *PIN_TABLES])
def test_every_row_has_every_column_and_grows_with_size(name: str) -> None:
    table = {**FASTENER_TABLES, **PIN_TABLES}[name]
    rows = list(table.values())
    columns = set(rows[0])
    for row in rows:
        assert set(row) == columns, name
        assert all(value > 0 for value in row.values()), name
    for column in columns:
        values = [row[column] for row in rows]
        assert values == sorted(values), f"{name}.{column} must not decrease with size"


def test_pitch_grows_with_size() -> None:
    pitches = [tables.PITCH[s] for s in tables.METRIC_SIZES]
    assert pitches == sorted(pitches)
    assert tables.PITCH["M8"] == 1.25


def test_lengths_filter_series_by_row_range() -> None:
    assert tables.lengths(tables.ISO4762["M8"], tables.SCREW_LENGTHS) == (
        12, 16, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 80,
    )
    for table, series in (
        (tables.ISO4762, tables.SCREW_LENGTHS),
        (tables.ISO4017, tables.SCREW_LENGTHS),
        (tables.ISO4026, tables.SCREW_LENGTHS),
        (tables.ISO8734, tables.PIN_LENGTHS),
        (tables.ISO1234, tables.COTTER_LENGTHS),
    ):
        for row in table.values():
            assert tables.lengths(row, series), row


def test_geometry_is_buildable() -> None:
    for size, row in tables.ISO4762.items():
        assert row["t"] < row["k"], size  # socket fits in the head
        assert row["s"] / 3**0.5 * 2 < row["dk"], size  # socket corners inside the head
    for size, row in tables.ISO7089.items():
        assert row["d1"] < row["d2"], size
    for size, row in tables.ISO1234.items():
        assert row["dw"] < row["c"], size  # eye is wider than the wire
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_stdparts.py -v`
Expected: FAIL with `ImportError: cannot import name 'InvalidSizeError'`.

- [ ] **Step 3: Add the errors**

Append to `src/pysolidedge/exceptions.py`:

```python
class StandardPartError(SolidEdgeError):
    """A standard part could not be resolved, found or built."""


class UnknownStandardError(StandardPartError):
    """A spec names a standard pysolidedge does not know."""


class InvalidSizeError(StandardPartError):
    """A size or length is not listed for the standard."""


class StandardPartBuildError(StandardPartError):
    """A built-in builder failed; the unsaved part was closed."""

    def __init__(self, spec: object, feature: str, detail: str = "") -> None:
        title = getattr(spec, "title", repr(spec))
        message = f"Building {title} failed at {feature}"
        if detail:
            message += f": {detail}"
        super().__init__(message)
        self.spec = spec
        self.feature = feature
```

In `src/pysolidedge/__init__.py`, extend the `from .exceptions import (...)` block and `__all__` with `InvalidSizeError`, `StandardPartBuildError`, `StandardPartError`, `UnknownStandardError` (keep both lists alphabetical).

- [ ] **Step 4: Create the package and tables**

`src/pysolidedge/stdparts/__init__.py`:

```python
"""Metric ISO standard parts: screws, nuts, washers and pins."""
```

`src/pysolidedge/stdparts/tables.py`:

```python
"""ISO dimension tables in millimeters. Plain data: no COM, no Solid Edge.

Each row holds nominal values. ``lmin``/``lmax`` bound the lengths listed for
the size; :func:`lengths` picks them from the standard's length series.
"""

from __future__ import annotations

METRIC_SIZES: tuple[str, ...] = (
    "M2", "M2.5", "M3", "M4", "M5", "M6", "M8", "M10", "M12", "M16", "M20", "M24",
)

#: ISO 261 coarse pitch.
PITCH: dict[str, float] = {
    "M2": 0.4, "M2.5": 0.45, "M3": 0.5, "M4": 0.7, "M5": 0.8, "M6": 1.0,
    "M8": 1.25, "M10": 1.5, "M12": 1.75, "M16": 2.0, "M20": 2.5, "M24": 3.0,
}

SCREW_LENGTHS: tuple[float, ...] = (
    2, 2.5, 3, 4, 5, 6, 8, 10, 12, 16, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70,
    80, 90, 100, 110, 120, 130, 140, 150, 160, 180, 200,
)
PIN_LENGTHS: tuple[float, ...] = (
    4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 35, 40, 45, 50,
    55, 60, 65, 70, 75, 80, 85, 90, 95, 100,
)
COTTER_LENGTHS: tuple[float, ...] = (
    4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 32, 36, 40, 45, 50, 56, 63,
    71, 80, 90, 100, 112, 125, 140, 160, 180, 200,
)


def _rows(columns: str, data: dict[str, tuple[float, ...]]) -> dict[str, dict[str, float]]:
    names = columns.split()
    return {key: dict(zip(names, values, strict=True)) for key, values in data.items()}


#: Socket head cap screw. dk head dia, k head height, s socket across flats,
#: t socket depth, b thread length.
ISO4762 = _rows("dk k s t b lmin lmax", {
    "M2": (3.8, 2, 1.5, 1.0, 16, 3, 20),
    "M2.5": (4.5, 2.5, 2, 1.1, 17, 4, 25),
    "M3": (5.5, 3, 2.5, 1.3, 18, 5, 30),
    "M4": (7, 4, 3, 2, 20, 6, 40),
    "M5": (8.5, 5, 4, 2.5, 22, 8, 50),
    "M6": (10, 6, 5, 3, 24, 10, 60),
    "M8": (13, 8, 6, 4, 28, 12, 80),
    "M10": (16, 10, 8, 5, 32, 16, 100),
    "M12": (18, 12, 10, 6, 36, 20, 120),
    "M16": (24, 16, 14, 8, 44, 25, 160),
    "M20": (30, 20, 17, 10, 52, 30, 200),
    "M24": (36, 24, 19, 12, 60, 40, 200),
})

#: Hex head screw, thread to the head. s across flats, k head height.
ISO4017 = _rows("s k lmin lmax", {
    "M2": (4, 1.4, 4, 20),
    "M2.5": (5, 1.7, 5, 25),
    "M3": (5.5, 2, 6, 30),
    "M4": (7, 2.8, 8, 40),
    "M5": (8, 3.5, 10, 50),
    "M6": (10, 4, 12, 60),
    "M8": (13, 5.3, 16, 80),
    "M10": (16, 6.4, 20, 100),
    "M12": (18, 7.5, 25, 120),
    "M16": (24, 10, 30, 150),
    "M20": (30, 12.5, 40, 150),
    "M24": (36, 15, 50, 150),
})

#: Hex socket set screw with flat point. s across flats, t socket depth,
#: dp point diameter.
ISO4026 = _rows("s t dp lmin lmax", {
    "M2": (0.9, 0.8, 1.0, 2, 10),
    "M2.5": (1.3, 1.2, 1.5, 2.5, 12),
    "M3": (1.5, 1.2, 2.0, 3, 16),
    "M4": (2, 1.5, 2.5, 4, 20),
    "M5": (2.5, 2, 3.5, 5, 25),
    "M6": (3, 2, 4, 6, 30),
    "M8": (4, 3, 5.5, 8, 40),
    "M10": (5, 4, 7, 10, 50),
    "M12": (6, 4.8, 8.5, 12, 60),
    "M16": (8, 6.4, 12, 16, 60),
    "M20": (10, 8, 15, 20, 60),
    "M24": (12, 10, 18, 25, 60),
})

#: Hex nut, style 1. s across flats, m height.
ISO4032 = _rows("s m", {
    "M2": (4, 1.6), "M2.5": (5, 2), "M3": (5.5, 2.4), "M4": (7, 3.2),
    "M5": (8, 4.7), "M6": (10, 5.2), "M8": (13, 6.8), "M10": (16, 8.4),
    "M12": (18, 10.8), "M16": (24, 14.8), "M20": (30, 18), "M24": (36, 21.5),
})

#: Plain washer, normal series. d1 hole, d2 outside diameter, h thickness.
ISO7089 = _rows("d1 d2 h", {
    "M2": (2.2, 5, 0.3), "M2.5": (2.7, 6, 0.5), "M3": (3.2, 7, 0.5),
    "M4": (4.3, 9, 0.8), "M5": (5.3, 10, 1), "M6": (6.4, 12, 1.6),
    "M8": (8.4, 16, 1.6), "M10": (10.5, 20, 2), "M12": (13, 24, 2.5),
    "M16": (17, 30, 3), "M20": (21, 37, 3), "M24": (25, 44, 4),
})

#: Hardened dowel pin, keyed by nominal diameter. c end chamfer.
ISO8734 = _rows("d c lmin lmax", {
    "2": (2, 0.35, 4, 20),
    "2.5": (2.5, 0.4, 5, 24),
    "3": (3, 0.5, 6, 30),
    "4": (4, 0.63, 8, 40),
    "5": (5, 0.8, 10, 50),
    "6": (6, 1.2, 12, 60),
    "8": (8, 1.6, 14, 80),
    "10": (10, 2, 18, 95),
    "12": (12, 2.5, 22, 100),
    "16": (16, 3, 26, 100),
    "20": (20, 3.5, 35, 100),
})

#: Split (cotter) pin, keyed by nominal (hole) diameter. dw wire diameter,
#: c eye (head) diameter.
ISO1234 = _rows("dw c lmin lmax", {
    "1.6": (1.4, 2.8, 8, 32),
    "2": (1.8, 3.6, 10, 40),
    "2.5": (2.3, 4.6, 12, 50),
    "3.2": (2.9, 5.8, 14, 63),
    "4": (3.7, 7.4, 18, 80),
    "5": (4.6, 9.2, 22, 100),
    "6.3": (5.9, 11.8, 32, 125),
    "8": (7.5, 15, 40, 160),
    "10": (9.5, 19, 45, 200),
    "13": (12.4, 24.8, 71, 200),
})


def lengths(row: dict[str, float], series: tuple[float, ...]) -> tuple[float, ...]:
    """The lengths from ``series`` that fall inside the row's ``lmin``..``lmax``."""
    return tuple(length for length in series if row["lmin"] <= length <= row["lmax"])
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `python -m pytest tests/test_stdparts.py -v`
Expected: all PASS. If `test_every_row_has_every_column_and_grows_with_size` fails, a table value is mistyped: compare that column with the ISO standard and fix the value, not the test.

- [ ] **Step 6: Run the whole suite**

Run: `python -m pytest -q`
Expected: no failures (live tests skipped).

- [ ] **Step 7: Commit**

```bash
git add src/pysolidedge/exceptions.py src/pysolidedge/__init__.py src/pysolidedge/stdparts tests/test_stdparts.py
git commit -m "Add standard part errors and ISO dimension tables"
```

---

### Task 2: Spec classes and parsing

**Files:**
- Create: `src/pysolidedge/stdparts/specs.py`
- Modify: `src/pysolidedge/stdparts/__init__.py`
- Test: `tests/test_stdparts.py`

**Interfaces:**
- Consumes: `tables.*`, `UnknownStandardError`, `InvalidSizeError` (Task 1).
- Produces: `FastenerSpec` (frozen dataclass, fields `size: str`, `length: float | None = None`; class attributes `standard: str` e.g. `"ISO4762"`, `description: str`); properties `dims -> dict[str, float]` (mm), `nominal_diameter -> float` (mm), `pitch -> float | None` (mm), `label -> str` (`"M8x30"`), `stem -> str` (`"ISO4762_M8x30"`), `standard_label -> str` (`"ISO 4762"`), `title -> str`; classmethods `valid_sizes() -> tuple[str, ...]`, `valid_lengths(size) -> tuple[float, ...]`. Subclasses `ISO4762, ISO4017, ISO4026, ISO4032, ISO7089, ISO8734, ISO1234`. `REGISTRY: dict[str, type[FastenerSpec]]`. `parse(text: str) -> FastenerSpec`. `as_spec(spec: str | FastenerSpec) -> FastenerSpec`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_stdparts.py` (move the import line into the import block at the top of the file):

```python
from pysolidedge.stdparts import ISO1234, ISO4032, ISO4762, ISO7089, ISO8734, specs


# --------------------------------------------------------------------- specs
def test_spec_names_and_dimensions() -> None:
    screw = ISO4762("M8", 30)
    assert screw.stem == "ISO4762_M8x30"
    assert screw.label == "M8x30"
    assert screw.standard_label == "ISO 4762"
    assert screw.title == "Socket head cap screw ISO 4762 M8x30"
    assert screw.dims["dk"] == 13
    assert screw.nominal_diameter == 8
    assert screw.pitch == 1.25


def test_specs_without_length_and_pins() -> None:
    assert ISO4032("M8").stem == "ISO4032_M8"
    assert ISO7089("M10").title == "Plain washer ISO 7089 M10"
    pin = ISO8734("6", 20)
    assert pin.stem == "ISO8734_6x20" and pin.nominal_diameter == 6 and pin.pitch is None
    assert ISO1234("3.2", 20).stem == "ISO1234_3.2x20"


def test_size_is_normalized() -> None:
    assert ISO4762("m8", 30.0) == ISO4762("M8", 30)


def test_invalid_size_lists_valid_sizes() -> None:
    with pytest.raises(InvalidSizeError, match=r"ISO 4762 has no size 'M7'.*M2, M2\.5"):
        ISO4762("M7", 30)


def test_invalid_length_lists_valid_lengths() -> None:
    with pytest.raises(InvalidSizeError, match=r"ISO 4762 M8 has no length 31.*12, 16, 20"):
        ISO4762("M8", 31)


def test_length_rules() -> None:
    with pytest.raises(InvalidSizeError, match="needs a length"):
        ISO4762("M8")
    with pytest.raises(InvalidSizeError, match="has no length"):
        ISO4032("M8", 10)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ISO4762 M8x30", ISO4762("M8", 30)),
        ("iso 4762 m8 x 30", ISO4762("M8", 30)),
        ("ISO4032 M8", ISO4032("M8")),
        ("ISO8734 6x20", ISO8734("6", 20)),
        ("ISO1234 3.2x20", ISO1234("3.2", 20)),
    ],
)
def test_parse(text: str, expected: specs.FastenerSpec) -> None:
    assert specs.parse(text) == expected


def test_parse_unknown_standard_lists_supported() -> None:
    with pytest.raises(UnknownStandardError, match="ISO1234, ISO4017, ISO4026"):
        specs.parse("DIN912 M8x30")


def test_parse_garbage() -> None:
    with pytest.raises(UnknownStandardError, match="Cannot read"):
        specs.parse("eight millimeter bolt")


def test_as_spec_passes_specs_through() -> None:
    spec = ISO4032("M8")
    assert specs.as_spec(spec) is spec
    assert specs.as_spec("ISO4032 M8") == spec
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_stdparts.py -v`
Expected: FAIL with `ImportError: cannot import name 'ISO1234' from 'pysolidedge.stdparts'`.

- [ ] **Step 3: Write `specs.py`**

```python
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
```

Note for `parse`: `"DIN912 M8x30"` does not match `_PATTERN` (no `ISO`), so it would hit the "Cannot read" branch. The test expects the supported-standards list, which both messages contain, so both branches satisfy `test_parse_unknown_standard_lists_supported`.

Note on equality: `ISO4762("M8", 30) == ISO4762("M8", 30.0)` because `__post_init__` stores `float(length)`; dataclass `__eq__` compares class and fields, so `ISO4032("M8") != ISO7089("M8")`.

- [ ] **Step 4: Re-export from the package**

Replace `src/pysolidedge/stdparts/__init__.py` with:

```python
"""Metric ISO standard parts: screws, nuts, washers and pins."""

from .specs import (
    ISO1234,
    ISO4017,
    ISO4026,
    ISO4032,
    ISO4762,
    ISO7089,
    ISO8734,
    FastenerSpec,
    parse,
)

__all__ = [
    "ISO1234",
    "ISO4017",
    "ISO4026",
    "ISO4032",
    "ISO4762",
    "ISO7089",
    "ISO8734",
    "FastenerSpec",
    "parse",
]
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `python -m pytest tests/test_stdparts.py -v`
Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add src/pysolidedge/stdparts tests/test_stdparts.py
git commit -m "Add standard part spec classes and spec-string parsing"
```

---

### Task 3: Resolver, providers and cache naming

**Files:**
- Create: `src/pysolidedge/stdparts/providers.py`
- Create: `src/pysolidedge/stdparts/builders.py` (version constant and dispatch only; builders come in Tasks 5–8)
- Modify: `src/pysolidedge/stdparts/__init__.py`
- Modify: `src/pysolidedge/application.py`
- Test: `tests/test_stdparts.py`

**Interfaces:**
- Consumes: `FastenerSpec`, `as_spec` (Task 2); `StandardPartError`, `StandardPartBuildError` (Task 1).
- Produces (`builders`): `BUILDER_VERSION: int = 1`; `BUILDERS: dict[str, Callable[[PartDocument, FastenerSpec], None]]`; `build(part, spec) -> None` (raises `StandardPartBuildError(spec, "builder", ...)` for an unregistered standard).
- Produces (`providers`): `Provider` protocol (`name: str`, `available() -> bool`, `find(spec) -> Path | None`, `make(spec, folder: Path) -> Path | None`); `file_name(spec, version=BUILDER_VERSION) -> str`; `LibraryProvider()` (stub: `available()` returns False; Task 9 replaces it); `BuiltinProvider(se)` with `path_for(spec, folder) -> Path` and `make(spec, folder) -> Path`.
- Produces (`stdparts`): `StandardParts(se, project, *, library=None, builtin=None)` with attribute `folder: Path` and methods `get(spec, *, source="auto", rebuild=False) -> Path`, `place(assembly, spec, origin=None, angles=(0.0, 0.0, 0.0), *, source="auto") -> Occurrence`.
- Produces (`application`): `SolidEdge.standard_parts(project) -> StandardParts`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_stdparts.py` (move the import lines into the import block at the top of the file):

```python
import logging
from pathlib import Path

from pysolidedge.stdparts import StandardParts, builders, providers


class FakeLibrary:
    name = "library"

    def __init__(self, available: bool = True, found: Path | None = None,
                 error: Exception | None = None) -> None:
        self._available = available
        self.found = found
        self.error = error
        self.calls: list[str] = []

    def available(self) -> bool:
        return self._available

    def find(self, spec):
        self.calls.append(spec.stem)
        if self.error:
            raise self.error
        return self.found

    def make(self, spec, folder):
        return None


class FakeBuiltin:
    name = "builtin"

    def __init__(self) -> None:
        self.built: list[str] = []

    def available(self) -> bool:
        return True

    def find(self, spec):
        return None

    def path_for(self, spec, folder: Path) -> Path:
        return folder / providers.file_name(spec)

    def make(self, spec, folder: Path) -> Path:
        self.built.append(spec.stem)
        folder.mkdir(parents=True, exist_ok=True)
        path = self.path_for(spec, folder)
        path.write_text("part")
        return path


def resolver(tmp_path: Path, library: FakeLibrary | None = None) -> tuple[StandardParts, FakeBuiltin]:
    builtin = FakeBuiltin()
    return StandardParts(None, tmp_path, library=library or FakeLibrary(available=False),
                         builtin=builtin), builtin


# ------------------------------------------------------------------ resolver
def test_file_name_carries_builder_version() -> None:
    spec = ISO4762("M8", 30)
    assert builders.BUILDER_VERSION == 1
    assert providers.file_name(spec) == "ISO4762_M8x30.par"
    assert providers.file_name(spec, version=2) == "ISO4762_M8x30_v2.par"


def test_cache_folder_is_project_stdparts(tmp_path: Path) -> None:
    std, _ = resolver(tmp_path)
    assert std.folder == tmp_path / "stdparts"


def test_project_document_uses_its_folder(tmp_path: Path) -> None:
    class Doc:
        path = tmp_path / "frame.asm"

    std = StandardParts(None, Doc(), library=FakeLibrary(False), builtin=FakeBuiltin())
    assert std.folder == tmp_path / "stdparts"


def test_unsaved_project_document_is_rejected() -> None:
    class Doc:
        path = None

    with pytest.raises(StandardPartError, match="Save the document"):
        StandardParts(None, Doc(), library=FakeLibrary(False), builtin=FakeBuiltin())


def test_library_part_wins_and_is_not_copied(tmp_path: Path) -> None:
    library_file = tmp_path / "lib" / "ISO 4762 M8x30.par"
    std, builtin = resolver(tmp_path, FakeLibrary(found=library_file))
    assert std.get("ISO4762 M8x30") == library_file
    assert builtin.built == []
    assert not (tmp_path / "stdparts").exists()


def test_builds_once_then_uses_cache(tmp_path: Path) -> None:
    std, builtin = resolver(tmp_path)
    first = std.get("ISO4762 M8x30")
    second = std.get(ISO4762("M8", 30))
    assert first == second == tmp_path / "stdparts" / "ISO4762_M8x30.par"
    assert builtin.built == ["ISO4762_M8x30"]


def test_rebuild_forces_new_build(tmp_path: Path) -> None:
    std, builtin = resolver(tmp_path)
    std.get("ISO4032 M8")
    std.get("ISO4032 M8", rebuild=True)
    assert builtin.built == ["ISO4032_M8", "ISO4032_M8"]


def test_source_builtin_skips_library(tmp_path: Path) -> None:
    library = FakeLibrary(found=tmp_path / "lib.par")
    std, builtin = resolver(tmp_path, library)
    std.get("ISO4032 M8", source="builtin")
    assert library.calls == [] and builtin.built == ["ISO4032_M8"]


def test_source_library_raises_when_unavailable(tmp_path: Path) -> None:
    std, builtin = resolver(tmp_path, FakeLibrary(available=False))
    with pytest.raises(StandardPartError, match="not available"):
        std.get("ISO4032 M8", source="library")
    assert builtin.built == []


def test_source_library_raises_when_part_missing(tmp_path: Path) -> None:
    std, _ = resolver(tmp_path, FakeLibrary(found=None))
    with pytest.raises(StandardPartError, match="not in the Solid Edge Standard Parts library"):
        std.get("ISO4032 M8", source="library")


def test_library_error_falls_back_with_warning(tmp_path: Path, caplog) -> None:
    std, builtin = resolver(tmp_path, FakeLibrary(error=RuntimeError("database offline")))
    with caplog.at_level(logging.WARNING, logger="pysolidedge.stdparts"):
        std.get("ISO4032 M8")
    assert builtin.built == ["ISO4032_M8"]
    assert "database offline" in caplog.text


def test_library_error_reraised_for_source_library(tmp_path: Path) -> None:
    std, _ = resolver(tmp_path, FakeLibrary(error=RuntimeError("database offline")))
    with pytest.raises(RuntimeError, match="database offline"):
        std.get("ISO4032 M8", source="library")


def test_unknown_source(tmp_path: Path) -> None:
    std, _ = resolver(tmp_path)
    with pytest.raises(ValueError, match="source"):
        std.get("ISO4032 M8", source="web")


def test_place_adds_resolved_file(tmp_path: Path) -> None:
    std, _ = resolver(tmp_path)

    class Assembly:
        def __init__(self) -> None:
            self.added: list[tuple] = []

        def add(self, path, origin=None, angles=(0.0, 0.0, 0.0)):
            self.added.append((Path(path), origin, angles))
            return "occurrence"

    asm = Assembly()
    assert std.place(asm, "ISO4032 M8", origin=(0.0, 0.0, 0.01)) == "occurrence"
    assert asm.added == [(tmp_path / "stdparts" / "ISO4032_M8.par", (0.0, 0.0, 0.01), (0.0, 0.0, 0.0))]


def test_build_rejects_unregistered_standard() -> None:
    saved = dict(builders.BUILDERS)
    builders.BUILDERS.clear()
    try:
        with pytest.raises(StandardPartBuildError, match="no built-in builder"):
            builders.build(None, ISO4032("M8"))
    finally:
        builders.BUILDERS.update(saved)


def test_library_stub_is_unavailable() -> None:
    assert providers.LibraryProvider().available() is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_stdparts.py -v`
Expected: FAIL with `ImportError: cannot import name 'StandardParts'`.

- [ ] **Step 3: Write `builders.py` (dispatch only)**

```python
"""Built-in models of ISO standard parts.

Geometry convention: the part axis is model Z, the top face of the part lies on
``Plane.TOP`` (z = 0) and the part extends toward -Z.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from ..exceptions import StandardPartBuildError

if TYPE_CHECKING:
    from ..part import PartDocument
    from .specs import FastenerSpec

#: Bump when a builder change alters geometry. Version N > 1 writes <stem>_vN.par.
BUILDER_VERSION = 1

Builder = Callable[["PartDocument", "FastenerSpec"], None]
BUILDERS: dict[str, Builder] = {}


def builder(standard: str) -> Callable[[Builder], Builder]:
    """Register a builder function for ``standard`` (e.g. ``"ISO4762"``)."""

    def register(func: Builder) -> Builder:
        BUILDERS[standard] = func
        return func

    return register


def build(part: PartDocument, spec: FastenerSpec) -> None:
    """Model ``spec`` into the empty ``part``."""
    func = BUILDERS.get(spec.standard)
    if func is None:
        raise StandardPartBuildError(spec, "builder", "no built-in builder for this standard")
    func(part, spec)
```

- [ ] **Step 4: Write `providers.py`**

```python
"""Where standard part files come from: the Siemens library or our own builders."""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from ..exceptions import StandardPartError
from . import builders

if TYPE_CHECKING:
    from .specs import FastenerSpec


class Provider(Protocol):
    name: str

    def available(self) -> bool: ...

    def find(self, spec: FastenerSpec) -> Path | None: ...

    def make(self, spec: FastenerSpec, folder: Path) -> Path | None: ...


def file_name(spec: FastenerSpec, version: int = builders.BUILDER_VERSION) -> str:
    """Cache file name: ``<stem>.par`` for version 1, ``<stem>_v<N>.par`` after."""
    return f"{spec.stem}.par" if version == 1 else f"{spec.stem}_v{version}.par"


class LibraryProvider:
    """The Siemens Solid Edge Standard Parts library (stub; see Task 9)."""

    name = "library"

    def available(self) -> bool:
        return False

    def find(self, spec: FastenerSpec) -> Path | None:
        return None

    def make(self, spec: FastenerSpec, folder: Path) -> Path | None:
        return None


class BuiltinProvider:
    """Models parts with pysolidedge and saves them into the cache folder."""

    name = "builtin"

    def __init__(self, se: Any) -> None:
        self.se = se

    def available(self) -> bool:
        return True

    def find(self, spec: FastenerSpec) -> Path | None:
        return None

    def path_for(self, spec: FastenerSpec, folder: Path) -> Path:
        return folder / file_name(spec)

    def make(self, spec: FastenerSpec, folder: Path) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        path = self.path_for(spec, folder)
        if path.exists():
            try:
                path.unlink()
            except OSError as exc:
                raise StandardPartError(
                    f"Cannot rebuild {path}: the file is in use. Close the documents that use it."
                ) from exc
        part = self.se.new_part()
        try:
            builders.build(part, spec)
            builders.apply_metadata(self.se, part, spec)
            part.save_as(path)
        except BaseException:
            with contextlib.suppress(Exception):
                part.close(save=False)
            with contextlib.suppress(OSError):
                path.unlink(missing_ok=True)
            raise
        part.close(save=False)
        return path
```

`builders.apply_metadata` is written in Task 5; `make` is only exercised by live tests from Task 5 on.

- [ ] **Step 5: Write the resolver**

Replace `src/pysolidedge/stdparts/__init__.py` with:

```python
"""Metric ISO standard parts: screws, nuts, washers and pins.

    std = se.standard_parts(project=assembly)
    std.place(assembly, "ISO4762 M8x30")
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..exceptions import StandardPartError
from .providers import BuiltinProvider, LibraryProvider, Provider
from .specs import (
    ISO1234,
    ISO4017,
    ISO4026,
    ISO4032,
    ISO4762,
    ISO7089,
    ISO8734,
    FastenerSpec,
    as_spec,
    parse,
)

if TYPE_CHECKING:
    from ..assembly import Occurrence

log = logging.getLogger("pysolidedge.stdparts")

SOURCES = ("auto", "library", "builtin")


class StandardParts:
    """Resolve standard parts: Siemens library first, then the project cache, then build."""

    def __init__(
        self,
        se: Any,
        project: Any,
        *,
        library: Provider | None = None,
        builtin: Any = None,
    ) -> None:
        self.se = se
        self.folder = _project_folder(project) / "stdparts"
        self.library = library if library is not None else LibraryProvider()
        self.builtin = builtin if builtin is not None else BuiltinProvider(se)
        self._library_checked = False

    def get(
        self, spec: str | FastenerSpec, *, source: str = "auto", rebuild: bool = False
    ) -> Path:
        """Path to the ``.par`` for ``spec``, building it if needed."""
        if source not in SOURCES:
            raise ValueError(f"source must be one of {SOURCES}, got {source!r}")
        spec = as_spec(spec)
        if source in ("auto", "library"):
            found = self._from_library(spec, required=source == "library")
            if found is not None:
                return found
        cached = self.builtin.path_for(spec, self.folder)
        if cached.exists() and not rebuild:
            return cached
        return self.builtin.make(spec, self.folder)

    def place(
        self,
        assembly: Any,
        spec: str | FastenerSpec,
        origin: tuple[float, float, float] | None = None,
        angles: tuple[float, float, float] = (0.0, 0.0, 0.0),
        *,
        source: str = "auto",
    ) -> Occurrence:
        """Resolve ``spec`` and add it to ``assembly`` (origin in meters, angles in degrees)."""
        return assembly.add(self.get(spec, source=source), origin, angles)

    def _from_library(self, spec: FastenerSpec, *, required: bool) -> Path | None:
        if not self.library.available():
            if required:
                raise StandardPartError(
                    "The Solid Edge Standard Parts library is not available on this machine."
                )
            if not self._library_checked:
                log.debug("Solid Edge Standard Parts library not available; building parts.")
                self._library_checked = True
            return None
        try:
            found = self.library.find(spec) or self.library.make(spec, self.folder)
        except Exception as exc:
            if required:
                raise
            log.warning("Standard Parts library failed for %s (%s); building it instead.",
                        spec.title, exc)
            return None
        if found is None and required:
            raise StandardPartError(f"{spec.title} is not in the Solid Edge Standard Parts library.")
        return found


def _project_folder(project: Any) -> Path:
    if isinstance(project, (str, os.PathLike)):
        return Path(project).expanduser().resolve()
    path = getattr(project, "path", None)
    if path is None:
        raise StandardPartError(
            "The project document has no file yet. Save the document, or pass a folder."
        )
    return Path(path).parent


__all__ = [
    "ISO1234",
    "ISO4017",
    "ISO4026",
    "ISO4032",
    "ISO4762",
    "ISO7089",
    "ISO8734",
    "BuiltinProvider",
    "FastenerSpec",
    "LibraryProvider",
    "StandardParts",
    "parse",
]
```

- [ ] **Step 6: Add `SolidEdge.standard_parts`**

In `src/pysolidedge/application.py`, add to the `if TYPE_CHECKING:` block:

```python
    from .stdparts import StandardParts
```

and add this method after `close_all`:

```python
    def standard_parts(self, project: Document | str | os.PathLike[str]) -> StandardParts:
        """Standard parts for ``project`` (a saved document or a folder).

        Built parts are cached in ``<project folder>\\stdparts``.
        """
        from .stdparts import StandardParts

        return StandardParts(self, project)
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `python -m pytest tests/test_stdparts.py -v`
Expected: all PASS.

- [ ] **Step 8: Run the whole suite and commit**

Run: `python -m pytest -q` — expected: no failures.

```bash
git add src/pysolidedge/stdparts src/pysolidedge/application.py tests/test_stdparts.py
git commit -m "Add standard parts resolver, providers and project cache"
```

---

### Task 4: Plane orientation and `PartDocument.thread()`

**Files:**
- Modify: `src/pysolidedge/constants.py`
- Modify: `src/pysolidedge/part.py`
- Test: `tests/test_stdparts.py`, `tests/test_stdparts_live.py` (create)

**Interfaces:**
- Produces (`constants`): `FeatureProperty.START = 29`, `FeatureProperty.END = 30`; module constants `FRONT_AXIAL_SIGN: int`, `RIGHT_AXIAL_SIGN: int` (each +1 or −1: the model-Z direction of sketch +y on that plane).
- Produces (`part`): `PartDocument.thread(start: float, end: float, pitch: float, major_diameter: float, *, internal: bool = False) -> Any` (meters; helical cutout along model Z from z=`start` to z=`end`; returns the feature). Module function `thread_depth(pitch: float) -> float` (= 5√3/16 · pitch).

- [ ] **Step 1: Add constants (initial guesses, measured in Step 3)**

In `src/pysolidedge/constants.py`, add to `class FeatureProperty`:

```python
    START = 29  # igStart: helix starts at the axis start point
    END = 30  # igEnd
```

and after `class FeatureProperty`:

```python
#: Model-Z direction of a sketch's +y axis on the FRONT (XZ) and RIGHT (YZ)
#: reference planes: +1 when sketch y points along +Z. Measured by
#: tests/test_stdparts_live.py::test_axial_signs on Solid Edge 2025.
FRONT_AXIAL_SIGN = 1
RIGHT_AXIAL_SIGN = 1
```

- [ ] **Step 2: Write the live orientation probe**

Create `tests/test_stdparts_live.py`:

```python
"""Live tests for pysolidedge.stdparts against a real Solid Edge.

Skipped unless PYSOLIDEDGE_LIVE=1. They start their own hidden Solid Edge and
quit only that process.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

from pysolidedge import Plane, Side, SolidEdge, constants
from pysolidedge.units import mm

pytestmark = [
    pytest.mark.solidedge,
    pytest.mark.skipif(os.environ.get("PYSOLIDEDGE_LIVE") != "1", reason="set PYSOLIDEDGE_LIVE=1"),
]


@pytest.fixture(scope="module")
def se() -> Iterator[SolidEdge]:
    app = SolidEdge.launch(visible=False)
    app.display_alerts = False
    yield app
    app.quit()


def measured_axial_sign(se: SolidEdge, plane: Plane) -> int:
    """Draw a 5 x 20 mm rectangle at sketch (0..5, 0..20) and see where the 20 mm went."""
    part = se.new_part()
    try:
        with part.sketch(plane) as sk:
            sk.rectangle((0, 0), (mm(5), mm(20)))
        part.extrude(sk, mm(1), side=Side.SYMMETRIC)
        box = part.bounding_box()
        size_z = box.max[2] - box.min[2]
        assert size_z == pytest.approx(mm(20), abs=1e-6), (
            f"sketch y on {plane.name} is not along model Z: box {box}"
        )
        return 1 if box.max[2] > mm(10) else -1
    finally:
        part.close()


def test_axial_signs(se: SolidEdge) -> None:
    front = measured_axial_sign(se, Plane.FRONT)
    right = measured_axial_sign(se, Plane.RIGHT)
    assert (front, right) == (constants.FRONT_AXIAL_SIGN, constants.RIGHT_AXIAL_SIGN), (
        f"Set FRONT_AXIAL_SIGN = {front} and RIGHT_AXIAL_SIGN = {right} in constants.py"
    )
```

- [ ] **Step 3: Run the probe and record the signs**

Run (PowerShell):

```powershell
$env:PYSOLIDEDGE_LIVE = "1"; python -m pytest tests/test_stdparts_live.py::test_axial_signs -v
```

Expected: PASS, or FAIL with `Set FRONT_AXIAL_SIGN = … and RIGHT_AXIAL_SIGN = …`. On that failure, put the printed values into `constants.py` and re-run until it passes. If it fails with "is not along model Z", stop and report: the builders' plane choice must change and this plan needs revising.

- [ ] **Step 4: Write the failing unit tests for `thread()`**

Append to `tests/test_stdparts.py` (move the import lines into the import block at the top of the file):

```python
import math

from pysolidedge.constants import FRONT_AXIAL_SIGN, FeatureProperty, Plane, Side
from pysolidedge.part import PartDocument, Sketch, thread_depth

from .fakes import Recorder
from .test_unit import FakeFeature, FakePart, FakeProfile


# -------------------------------------------------------------------- thread
def threaded_part(monkeypatch: pytest.MonkeyPatch) -> tuple[PartDocument, FakePart, list]:
    raw = FakePart()
    raw.Models.items.append(raw.model)
    raw.model.HelixCutouts = Recorder("helix", {"AddFinite": FakeFeature("helix")})
    made: list[tuple[Plane, Sketch]] = []

    def fake_sketch(self: PartDocument, plane: Plane = Plane.TOP) -> Sketch:
        sketch = Sketch(FakeProfile(), None)
        made.append((plane, sketch))
        return sketch

    monkeypatch.setattr(PartDocument, "sketch", fake_sketch)
    return PartDocument(raw), raw, made


def profile_points(sketch: Sketch) -> list[tuple[float, float]]:
    """Start points of the profile's lines, excluding the axis (the first line)."""
    lines = sketch.com.Lines2d.calls[1:]
    return [(args[0], args[1] * FRONT_AXIAL_SIGN) for _, args in lines]


def test_thread_calls_helix_cutout(monkeypatch: pytest.MonkeyPatch) -> None:
    part, raw, made = threaded_part(monkeypatch)
    pitch, d = 0.00125, 0.008
    assert part.thread(-0.04, -0.01, pitch, d) == "helix"
    (plane, sketch), = made
    assert plane == Plane.FRONT
    name, args = raw.model.HelixCutouts.calls[0]
    assert name == "AddFinite"
    axis, start, count, sections, side, height, p, turns, direction = args
    assert axis == "ref-axis" and start == FeatureProperty.START and count == 1
    assert len(sections) == 1 and side == Side.RIGHT and direction == Side.RIGHT
    assert height == pytest.approx(0.03) and p == pitch
    assert turns == pytest.approx(0.03 / pitch)


def test_external_thread_profile_is_iso_68_groove(monkeypatch: pytest.MonkeyPatch) -> None:
    part, _, made = threaded_part(monkeypatch)
    pitch, d = 0.001, 0.008
    part.thread(-0.02, 0.0, pitch, d)
    points = profile_points(made[0][1])
    radii = sorted({round(r, 9) for r, _ in points})
    assert radii == [round(d / 2 - thread_depth(pitch), 9), round(d / 2 + 0.1 * pitch, 9)]
    inner = sorted(z for r, z in points if math.isclose(r, radii[0], abs_tol=1e-9))
    outer = sorted(z for r, z in points if math.isclose(r, radii[1], abs_tol=1e-9))
    assert inner[1] - inner[0] == pytest.approx(pitch / 4)
    assert outer[1] - outer[0] == pytest.approx(7 * pitch / 8 + 0.2 * pitch * math.tan(math.radians(30)))
    assert sum(inner) / 2 == pytest.approx(-0.02)  # profile centered on the start


def test_internal_thread_profile_points_outward(monkeypatch: pytest.MonkeyPatch) -> None:
    part, _, made = threaded_part(monkeypatch)
    pitch, d = 0.001, 0.008
    part.thread(-0.01, 0.001, pitch, d, internal=True)
    points = profile_points(made[0][1])
    radii = sorted({round(r, 9) for r, _ in points})
    assert radii == [round(d / 2 - thread_depth(pitch) - 0.1 * pitch, 9), round(d / 2, 9)]
    outer = sorted(z for r, z in points if math.isclose(r, radii[1], abs_tol=1e-9))
    assert outer[1] - outer[0] == pytest.approx(pitch / 8)


def test_thread_validates_arguments(monkeypatch: pytest.MonkeyPatch) -> None:
    part, _, _ = threaded_part(monkeypatch)
    with pytest.raises(ValueError, match="end"):
        part.thread(0.0, -0.01, 0.001, 0.008)
    with pytest.raises(ValueError, match="pitch"):
        part.thread(-0.01, 0.0, 0.0, 0.008)
```

- [ ] **Step 5: Run tests to verify they fail**

Run: `python -m pytest tests/test_stdparts.py -v -k thread`
Expected: FAIL with `ImportError: cannot import name 'thread_depth'`.

- [ ] **Step 6: Implement `thread()`**

In `src/pysolidedge/part.py`:

1. Extend the constants import with `FRONT_AXIAL_SIGN` and `FeatureProperty`.
2. Add after `_signed_area`:

```python
def thread_depth(pitch: float) -> float:
    """ISO 68-1 basic thread depth 5H/8, with H = sqrt(3)/2 * pitch."""
    return 5 * math.sqrt(3) / 16 * pitch
```

3. Add this method to `PartDocument`, after `chamfer`:

```python
    def thread(
        self,
        start: float,
        end: float,
        pitch: float,
        major_diameter: float,
        *,
        internal: bool = False,
    ) -> Any:
        """Cut a right-hand ISO 68-1 thread along the model Z axis from ``start`` to ``end``.

        External threads cut a groove into a shaft of ``major_diameter``;
        ``internal=True`` cuts outward from a bore of the minor diameter. The
        groove profile is drawn on the FRONT plane, centered on ``start``.
        """
        self._require_body("thread")
        _positive(pitch, "pitch")
        _positive(major_diameter, "major_diameter")
        if end <= start:
            raise ValueError(f"end ({end!r}) must be above start ({start!r})")
        depth = thread_depth(pitch)
        over = 0.1 * pitch  # reach past the surface so no face is left coincident
        flare = 2 * over * math.tan(math.radians(30))
        r_major = major_diameter / 2
        if internal:
            narrow_r, narrow_w = r_major, pitch / 8
            wide_r, wide_w = r_major - depth - over, 3 * pitch / 4 + flare
        else:
            narrow_r, narrow_w = r_major - depth, pitch / 4
            wide_r, wide_w = r_major + over, 7 * pitch / 8 + flare

        def pt(r: float, z: float) -> Point2D:
            return (r, FRONT_AXIAL_SIGN * z)

        with self.sketch(Plane.FRONT) as sk:
            sk.axis_of_revolution(pt(0.0, start), pt(0.0, end))
            sk.polyline([
                pt(narrow_r, start - narrow_w / 2),
                pt(narrow_r, start + narrow_w / 2),
                pt(wide_r, start + wide_w / 2),
                pt(wide_r, start - wide_w / 2),
            ])
        height = end - start
        cutouts = call(lambda: self.model.HelixCutouts)
        return _checked(
            call(cutouts.AddFinite, sk.axis, int(FeatureProperty.START), 1,
                 com_list([sk._ready()]), int(Side.RIGHT), height, pitch,
                 height / pitch, int(Side.RIGHT), context="Creating thread"),
            "thread",
        )
```

4. Add `"thread": "Check that the thread lies on the body and the pitch suits the diameter.",` to `_FAILURE_HINTS`, and `"thread_depth"` to `__all__`.

- [ ] **Step 7: Run unit tests to verify they pass**

Run: `python -m pytest tests/test_stdparts.py -v`
Expected: all PASS.

- [ ] **Step 8: Write the live thread test**

Append to `tests/test_stdparts_live.py` (move the import lines into the import block at the top of the file):

```python
import math

from pysolidedge.part import thread_depth


def test_thread_cuts_a_rod(se: SolidEdge) -> None:
    """An M8 rod, 30 mm long, threaded for 20 mm, loses about the groove volume."""
    s = constants.FRONT_AXIAL_SIGN
    part = se.new_part()
    try:
        with part.sketch(Plane.FRONT) as sk:
            sk.axis_of_revolution((0, 0), (0, s * -mm(30)))
            sk.polyline([(0, 0), (mm(4), 0), (mm(4), s * -mm(30)), (0, s * -mm(30))])
        part.revolve(sk)
        before = part.physical_properties().volume
        part.thread(-mm(30), -mm(10), mm(1.25), mm(8))
        after = part.physical_properties().volume
        p, h = mm(1.25), thread_depth(mm(1.25))
        a, b = p / 4, 7 * p / 8
        r1 = mm(4) - h
        rbar = r1 + h * (a + 2 * b) / (3 * (a + b))
        groove = 2 * math.pi * rbar * (a + b) / 2 * h / p * mm(20)
        assert before - after == pytest.approx(groove, rel=0.05)
        assert sorted(part.bounding_box().size) == pytest.approx(
            sorted((mm(8), mm(8), mm(30))), abs=mm(0.01)
        )
    finally:
        part.close()
```

- [ ] **Step 9: Run the live thread test**

Run: `$env:PYSOLIDEDGE_LIVE = "1"; python -m pytest tests/test_stdparts_live.py -v`
Expected: PASS.
If it fails with `FeatureError: thread() failed`, change the `ProfileSide` argument (the 5th `AddFinite` argument) from `Side.RIGHT` to `Side.LEFT`, update the `side` assertion in `test_thread_calls_helix_cutout`, and re-run both test files.

- [ ] **Step 10: Check handedness by eye**

Run:

```powershell
$env:PYSOLIDEDGE_LIVE = "1"; python -c "from pysolidedge import SolidEdge, Plane, constants as c; from pysolidedge.units import mm; se = SolidEdge.connect(); p = se.new_part(); s = c.FRONT_AXIAL_SIGN; sk = p.sketch(Plane.FRONT); sk.axis_of_revolution((0, 0), (0, s * -mm(30))); sk.polyline([(0, 0), (mm(4), 0), (mm(4), s * -mm(30)), (0, s * -mm(30))]); p.revolve(sk); p.thread(-mm(30), -mm(10), mm(3), mm(8))"
```

In the open Solid Edge window, look at the rod from the front (Z up). Right-hand thread: the visible groove lines rise from left to right on the near side. If they fall from left to right, change the last `AddFinite` argument (`HelixDir`) from `Side.RIGHT` to `Side.LEFT`, update `direction` in `test_thread_calls_helix_cutout`, and re-run the unit tests. Close the test part without saving. This step uses `connect()`, so it doesn't quit your session.

- [ ] **Step 11: Commit**

```bash
git add src/pysolidedge/constants.py src/pysolidedge/part.py tests/test_stdparts.py tests/test_stdparts_live.py
git commit -m "Add PartDocument.thread() with ISO 68-1 helical cutout"
```

---

### Task 5: Builder helpers and ISO 4762 socket head cap screw

**Files:**
- Modify: `src/pysolidedge/stdparts/builders.py`
- Create: `tests/stdparts_expect.py`
- Modify: `tests/test_stdparts_live.py`

**Interfaces:**
- Consumes: `PartDocument.thread`, `thread_depth`, `FRONT_AXIAL_SIGN` (Task 4); `BuiltinProvider.make` (Task 3); `FastenerSpec` (Task 2).
- Produces (`builders`): `step(spec, feature)` context manager; `axial(r, z, sign=FRONT_AXIAL_SIGN) -> Point2D`; `revolved(part, points_rz, *, cut=False)`; `hex_prism(part, across_flats, height)`; `hex_socket(part, across_flats, depth)`; `corner_chamfer(part, across_flats, z_face, toward)`; `apply_metadata(se, part, spec)`; builder `socket_head_cap_screw` registered for `"ISO4762"`.
- Produces (`tests/stdparts_expect.py`): `thread_loss(d, p, length, *, internal=False)`, `corner_loss(r, c)`, `hex_area(s)`, `socket_loss(s, t)`, `hex_chamfer_loss(s)`, `iso4762(spec) -> tuple[envelope_mm, volume_mm3]`.

- [ ] **Step 1: Write the analytic volume helpers**

Create `tests/stdparts_expect.py`:

```python
"""Expected envelopes (mm) and volumes (mm^3) of built standard parts.

The formulas follow the builders' geometry: Pappus's theorem for revolved
grooves and chamfers, a numeric sum for the hex corner chamfer.
"""

from __future__ import annotations

import math

from pysolidedge.part import thread_depth

SQ3 = math.sqrt(3)
TAN30 = math.tan(math.radians(30))


def _trapezoid(r1: float, a: float, r2: float, b: float) -> tuple[float, float]:
    """Area and centroid radius of a trapezoid with width a at r1 and b at r2."""
    area = (a + b) / 2 * abs(r2 - r1)
    rbar = r1 + (r2 - r1) * (a + 2 * b) / (3 * (a + b))
    return area, rbar


def thread_loss(d: float, p: float, length: float, *, internal: bool = False) -> float:
    """Material removed by an ISO 68-1 groove over ``length`` (only inside the part)."""
    h = thread_depth(p)
    if internal:
        area, rbar = _trapezoid(d / 2 - h, 3 * p / 4, d / 2, p / 8)
    else:
        area, rbar = _trapezoid(d / 2 - h, p / 4, d / 2, 7 * p / 8)
    return 2 * math.pi * rbar * area / p * length


def corner_loss(r: float, c: float) -> float:
    """45-degree chamfer with legs ``c`` on an outer corner at radius ``r``."""
    return 2 * math.pi * (r - c / 3) * c * c / 2


def hex_area(s: float) -> float:
    return SQ3 / 2 * s * s


def socket_loss(s: float, t: float) -> float:
    rc = s / SQ3
    cone = math.pi * rc * rc * (rc / math.tan(math.radians(59))) / 3
    return hex_area(s) * t + cone


def hex_chamfer_loss(s: float, n: int = 400) -> float:
    """Volume a 30-degree corner chamfer starting at 0.95 s/2 removes from a hex."""
    r1 = 0.95 * s / 2
    rc = s / SQ3
    cell = 2 * rc / n
    normals = [(math.cos(math.radians(a)), math.sin(math.radians(a))) for a in (30, 90, 150)]
    total = 0.0
    for i in range(n):
        x = -rc + (i + 0.5) * cell
        for j in range(n):
            y = -rc + (j + 0.5) * cell
            if all(abs(x * nx + y * ny) <= s / 2 for nx, ny in normals):
                r = math.hypot(x, y)
                if r > r1:
                    total += (r - r1) * TAN30
    return total * cell * cell


def iso4762(spec) -> tuple[tuple[float, float, float], float]:
    d, p, l = spec.nominal_diameter, spec.pitch, spec.length
    dk, k, s, t, b = (spec.dims[n] for n in ("dk", "k", "s", "t", "b"))
    tip = -k - l
    thread_len = min(tip + min(b, l), -k - p) - tip
    volume = (
        math.pi * (dk / 2) ** 2 * k
        + math.pi * (d / 2) ** 2 * l
        - corner_loss(d / 2, thread_depth(p))
        - socket_loss(s, t)
        - thread_loss(d, p, thread_len)
    )
    return (dk, dk, k + l), volume
```

- [ ] **Step 2: Write the failing live test**

Append to `tests/test_stdparts_live.py` (move the import lines into the import block at the top of the file):

```python
from pathlib import Path

from pysolidedge.stdparts import StandardParts, parse

from . import stdparts_expect as expect


@pytest.fixture(scope="module")
def std(se: SolidEdge, tmp_path_factory: pytest.TempPathFactory) -> StandardParts:
    return se.standard_parts(project=tmp_path_factory.mktemp("project"))


def check_built(se: SolidEdge, std: StandardParts, text: str, expected) -> Path:
    spec = parse(text)
    envelope, volume = expected(spec)
    path = std.get(spec, source="builtin")
    assert path == std.folder / f"{spec.stem}.par"
    part = se.open(path)
    try:
        assert sorted(part.bounding_box().size) == pytest.approx(
            sorted(mm(v) for v in envelope), abs=mm(0.01)
        )
        assert part.physical_properties(density=7850).volume == pytest.approx(
            volume * 1e-9, rel=0.03
        )
        assert part.properties.custom["Standard"] == spec.standard_label
        assert part.properties.summary["Title"] == spec.title
    finally:
        part.close()
    return path


@pytest.mark.parametrize("text", ["ISO4762 M8x30", "ISO4762 M8x60", "ISO4762 M2x10"])
def test_socket_head_cap_screw(se: SolidEdge, std: StandardParts, text: str) -> None:
    check_built(se, std, text, expect.iso4762)
```

Run: `$env:PYSOLIDEDGE_LIVE = "1"; python -m pytest tests/test_stdparts_live.py -v -k socket_head`
Expected: FAIL with `AttributeError: module 'pysolidedge.stdparts.builders' has no attribute 'apply_metadata'`.

- [ ] **Step 3: Write the builder helpers and ISO 4762 builder**

Replace `src/pysolidedge/stdparts/builders.py` with:

```python
"""Built-in models of ISO standard parts.

Geometry convention: the part axis is model Z, the top face of the part lies on
``Plane.TOP`` (z = 0) and the part extends toward -Z. Revolved profiles are
given as (radius, z) points in meters and drawn on ``Plane.FRONT``.
"""

from __future__ import annotations

import contextlib
import math
import warnings
from collections.abc import Callable, Iterator, Sequence
from typing import TYPE_CHECKING, Any

from ..constants import FRONT_AXIAL_SIGN, Plane, Side
from ..exceptions import SolidEdgeError, StandardPartBuildError
from ..part import thread_depth
from ..units import mm

if TYPE_CHECKING:
    from ..part import PartDocument
    from .specs import FastenerSpec

#: Bump when a builder change alters geometry. Version N > 1 writes <stem>_vN.par.
BUILDER_VERSION = 1

TAN30 = math.tan(math.radians(30))
SQ3 = math.sqrt(3)

Point2D = tuple[float, float]
Builder = Callable[["PartDocument", "FastenerSpec"], None]
BUILDERS: dict[str, Builder] = {}


def builder(standard: str) -> Callable[[Builder], Builder]:
    """Register a builder function for ``standard`` (e.g. ``"ISO4762"``)."""

    def register(func: Builder) -> Builder:
        BUILDERS[standard] = func
        return func

    return register


def build(part: PartDocument, spec: FastenerSpec) -> None:
    """Model ``spec`` into the empty ``part``."""
    func = BUILDERS.get(spec.standard)
    if func is None:
        raise StandardPartBuildError(spec, "builder", "no built-in builder for this standard")
    func(part, spec)


@contextlib.contextmanager
def step(spec: FastenerSpec, feature: str) -> Iterator[None]:
    """Turn a failure inside the block into StandardPartBuildError(spec, feature)."""
    try:
        yield
    except StandardPartBuildError:
        raise
    except (SolidEdgeError, ValueError) as exc:
        raise StandardPartBuildError(spec, feature, str(exc)) from exc


# ------------------------------------------------------------------ geometry
def axial(r: float, z: float, sign: int = FRONT_AXIAL_SIGN) -> Point2D:
    """A (radius, z) point in the FRONT plane's sketch coordinates."""
    return (r, sign * z)


def revolved(part: PartDocument, points_rz: Sequence[Point2D], *, cut: bool = False) -> Any:
    """Revolve a closed (radius, z) polygon 360 degrees about the model Z axis."""
    zs = [z for _, z in points_rz]
    with part.sketch(Plane.FRONT) as sk:
        sk.axis_of_revolution(axial(0.0, max(zs)), axial(0.0, min(zs)))
        sk.polyline([axial(r, z) for r, z in points_rz])
    return part.revolve_cut(sk) if cut else part.revolve(sk)


def hex_prism(part: PartDocument, across_flats: float, height: float) -> Any:
    """Hexagon on the TOP plane, extruded from z = 0 down to z = -height."""
    with part.sketch(Plane.TOP) as sk:
        sk.polygon((0.0, 0.0), across_flats / SQ3, 6)
    return part.extrude(sk, height, side=Side.LEFT)


def hex_socket(part: PartDocument, across_flats: float, depth: float) -> None:
    """Hex socket from the top face down to ``depth``, with a 118-degree drill point."""
    with part.sketch(Plane.TOP) as sk:
        sk.polygon((0.0, 0.0), across_flats / SQ3, 6)
    part.cut(sk, depth, side=Side.LEFT)
    rc = across_flats / SQ3
    cone = rc / math.tan(math.radians(59))
    revolved(part, [(0.0, -depth), (rc, -depth), (0.0, -depth - cone)], cut=True)


def corner_chamfer(part: PartDocument, across_flats: float, z_face: float, toward: int) -> None:
    """30-degree chamfer on the corners of a hex face at ``z_face``.

    ``toward`` is the direction of the body from the face: -1 for a top face,
    +1 for a bottom face.
    """
    r1 = 0.95 * across_flats / 2
    r2 = across_flats / SQ3 + mm(0.5)
    dz = (r2 - r1) * TAN30
    revolved(part, [(r1, z_face), (r2, z_face), (r2, z_face + toward * dz)], cut=True)


# ------------------------------------------------------------------ metadata
def apply_metadata(se: Any, part: PartDocument, spec: FastenerSpec) -> None:
    """Title, custom properties and steel material."""
    part.properties.summary["Title"] = spec.title
    custom = part.properties.custom
    custom["Standard"] = spec.standard_label
    custom["Size"] = spec.size
    if spec.length is not None:
        custom["Length"] = f"{spec.length:g} mm"
    custom["pysolidedge.stdparts.version"] = BUILDER_VERSION
    part.properties.save()
    try:
        table = se.com.GetMaterialTable()
        table.ApplyMaterial(part.com, "Steel")
    except Exception as exc:  # noqa: BLE001 - the material library differs per site
        warnings.warn(f"Could not assign material 'Steel' to {spec.stem}: {exc}", stacklevel=2)


# ------------------------------------------------------------------ builders
@builder("ISO4762")
def socket_head_cap_screw(part: PartDocument, spec: FastenerSpec) -> None:
    d, p, l = mm(spec.nominal_diameter), mm(spec.pitch), mm(spec.length)
    dk, k, s, t, b = (mm(spec.dims[n]) for n in ("dk", "k", "s", "t", "b"))
    ch = thread_depth(p)
    tip = -k - l
    with step(spec, "head and shank"):
        revolved(part, [
            (0.0, 0.0), (dk / 2, 0.0), (dk / 2, -k), (d / 2, -k),
            (d / 2, tip + ch), (d / 2 - ch, tip), (0.0, tip),
        ])
    with step(spec, "hex socket"):
        hex_socket(part, s, t)
    with step(spec, "thread"):
        part.thread(tip, min(tip + min(b, l), -k - p), p, d)
```

`spec.pitch` and `spec.length` are `float | None` in the type; the builders only run for specs where they are set. Static type checkers may want `assert spec.length is not None` at the top of each builder; add it if `mypy` complains.

- [ ] **Step 4: Run the live tests to verify they pass**

Run: `$env:PYSOLIDEDGE_LIVE = "1"; python -m pytest tests/test_stdparts_live.py -v`
Expected: all PASS. If the volume misses by more than 3%, open the built `.par` (its path is in the test's `tmp_path`) and compare the feature tree to the builder before touching the tolerance.

- [ ] **Step 5: Run the unit suite and commit**

Run: `python -m pytest -q` — expected: no failures.

```bash
git add src/pysolidedge/stdparts/builders.py tests/stdparts_expect.py tests/test_stdparts_live.py
git commit -m "Build ISO 4762 socket head cap screws with modeled threads"
```

---

### Task 6: ISO 4017 hex screw and ISO 4026 set screw

**Files:**
- Modify: `src/pysolidedge/stdparts/builders.py`
- Modify: `tests/stdparts_expect.py`, `tests/test_stdparts_live.py`

**Interfaces:**
- Consumes: `hex_prism`, `corner_chamfer`, `hex_socket`, `revolved`, `step`, `builder` (Task 5).
- Produces: builders `hex_head_screw` (`"ISO4017"`), `set_screw_flat_point` (`"ISO4026"`); expect functions `iso4017(spec)`, `iso4026(spec)`.

- [ ] **Step 1: Add expected volumes**

Append to `tests/stdparts_expect.py`:

```python
def iso4017(spec) -> tuple[tuple[float, float, float], float]:
    d, p, l = spec.nominal_diameter, spec.pitch, spec.length
    s, k = spec.dims["s"], spec.dims["k"]
    volume = (
        hex_area(s) * k
        - hex_chamfer_loss(s)
        + math.pi * (d / 2) ** 2 * l
        - corner_loss(d / 2, thread_depth(p))
        - thread_loss(d, p, l - p)
    )
    return (2 * s / SQ3, s, k + l), volume


def iso4026(spec) -> tuple[tuple[float, float, float], float]:
    d, p, l = spec.nominal_diameter, spec.pitch, spec.length
    s, t, dp = spec.dims["s"], spec.dims["t"], spec.dims["dp"]
    volume = (
        math.pi * (d / 2) ** 2 * l
        - corner_loss(d / 2, thread_depth(p))
        - corner_loss(d / 2, (d - dp) / 2)
        - socket_loss(s, t)
        - thread_loss(d, p, l)
    )
    return (d, d, l), volume
```

- [ ] **Step 2: Write the failing live tests**

Append to `tests/test_stdparts_live.py`:

```python
@pytest.mark.parametrize("text", ["ISO4017 M8x30", "ISO4017 M12x50"])
def test_hex_head_screw(se: SolidEdge, std: StandardParts, text: str) -> None:
    check_built(se, std, text, expect.iso4017)


@pytest.mark.parametrize("text", ["ISO4026 M8x12", "ISO4026 M5x5"])
def test_set_screw(se: SolidEdge, std: StandardParts, text: str) -> None:
    check_built(se, std, text, expect.iso4026)
```

Run: `$env:PYSOLIDEDGE_LIVE = "1"; python -m pytest tests/test_stdparts_live.py -v -k "hex_head or set_screw"`
Expected: FAIL with `StandardPartBuildError: Building Hex head screw ISO 4017 M8x30 failed at builder: no built-in builder for this standard`.

- [ ] **Step 3: Add the builders**

Append to `src/pysolidedge/stdparts/builders.py`:

```python
@builder("ISO4017")
def hex_head_screw(part: PartDocument, spec: FastenerSpec) -> None:
    d, p, l = mm(spec.nominal_diameter), mm(spec.pitch), mm(spec.length)
    s, k = mm(spec.dims["s"]), mm(spec.dims["k"])
    ch = thread_depth(p)
    tip = -k - l
    with step(spec, "head"):
        hex_prism(part, s, k)
    with step(spec, "head chamfer"):
        corner_chamfer(part, s, 0.0, -1)
    with step(spec, "shank"):
        revolved(part, [(0.0, -k), (d / 2, -k), (d / 2, tip + ch), (d / 2 - ch, tip), (0.0, tip)])
    with step(spec, "thread"):
        part.thread(tip, -k - p, p, d)


@builder("ISO4026")
def set_screw_flat_point(part: PartDocument, spec: FastenerSpec) -> None:
    d, p, l = mm(spec.nominal_diameter), mm(spec.pitch), mm(spec.length)
    s, t, dp = mm(spec.dims["s"]), mm(spec.dims["t"]), mm(spec.dims["dp"])
    ch = thread_depth(p)
    q = (d - dp) / 2
    with step(spec, "body"):
        revolved(part, [
            (0.0, 0.0), (d / 2 - ch, 0.0), (d / 2, -ch),
            (d / 2, -l + q), (dp / 2, -l), (0.0, -l),
        ])
    with step(spec, "hex socket"):
        hex_socket(part, s, t)
    with step(spec, "thread"):
        part.thread(-l, 0.0, p, d)
```

- [ ] **Step 4: Run the live tests to verify they pass**

Run: `$env:PYSOLIDEDGE_LIVE = "1"; python -m pytest tests/test_stdparts_live.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add src/pysolidedge/stdparts/builders.py tests/stdparts_expect.py tests/test_stdparts_live.py
git commit -m "Build ISO 4017 hex screws and ISO 4026 set screws"
```

---

### Task 7: ISO 4032 hex nut and ISO 7089 washer

**Files:**
- Modify: `src/pysolidedge/stdparts/builders.py`
- Modify: `tests/stdparts_expect.py`, `tests/test_stdparts_live.py`

**Interfaces:**
- Consumes: Task 5 helpers; `PartDocument.cut` through-all; `PartDocument.thread(internal=True)`.
- Produces: builders `hex_nut` (`"ISO4032"`), `plain_washer` (`"ISO7089"`); expect functions `iso4032(spec)`, `iso7089(spec)`.

- [ ] **Step 1: Add expected volumes**

Append to `tests/stdparts_expect.py`:

```python
def iso4032(spec) -> tuple[tuple[float, float, float], float]:
    d, p = spec.nominal_diameter, spec.pitch
    s, m = spec.dims["s"], spec.dims["m"]
    d1 = d - 2 * thread_depth(p)
    volume = (
        (hex_area(s) - math.pi * (d1 / 2) ** 2) * m
        - 2 * hex_chamfer_loss(s)
        - thread_loss(d, p, m, internal=True)
    )
    return (2 * s / SQ3, s, m), volume


def iso7089(spec) -> tuple[tuple[float, float, float], float]:
    d1, d2, h = spec.dims["d1"], spec.dims["d2"], spec.dims["h"]
    return (d2, d2, h), math.pi / 4 * (d2 * d2 - d1 * d1) * h
```

- [ ] **Step 2: Write the failing live tests**

Append to `tests/test_stdparts_live.py`:

```python
@pytest.mark.parametrize("text", ["ISO4032 M8", "ISO4032 M3"])
def test_hex_nut(se: SolidEdge, std: StandardParts, text: str) -> None:
    check_built(se, std, text, expect.iso4032)


@pytest.mark.parametrize("text", ["ISO7089 M8", "ISO7089 M24"])
def test_washer(se: SolidEdge, std: StandardParts, text: str) -> None:
    check_built(se, std, text, expect.iso7089)
```

Run: `$env:PYSOLIDEDGE_LIVE = "1"; python -m pytest tests/test_stdparts_live.py -v -k "nut or washer"`
Expected: FAIL with `no built-in builder for this standard`.

- [ ] **Step 3: Add the builders**

Append to `src/pysolidedge/stdparts/builders.py`:

```python
@builder("ISO4032")
def hex_nut(part: PartDocument, spec: FastenerSpec) -> None:
    d, p = mm(spec.nominal_diameter), mm(spec.pitch)
    s, m = mm(spec.dims["s"]), mm(spec.dims["m"])
    minor = d - 2 * thread_depth(p)
    with step(spec, "body"):
        hex_prism(part, s, m)
    with step(spec, "bore"):
        with part.sketch(Plane.TOP) as sk:
            sk.circle((0.0, 0.0), minor / 2)
        part.cut(sk)
    with step(spec, "corner chamfers"):
        corner_chamfer(part, s, 0.0, -1)
        corner_chamfer(part, s, -m, 1)
    with step(spec, "thread"):
        part.thread(-m - p, p, p, d, internal=True)


@builder("ISO7089")
def plain_washer(part: PartDocument, spec: FastenerSpec) -> None:
    d1, d2, h = (mm(spec.dims[n]) for n in ("d1", "d2", "h"))
    with step(spec, "body"):
        revolved(part, [(d1 / 2, 0.0), (d2 / 2, 0.0), (d2 / 2, -h), (d1 / 2, -h)])
```

`revolved()` draws its axis from the profile's highest to lowest z at radius 0, which for the washer is a separate line beside the ring. If the washer fails with `ProfileError` because the axis line is open, change `revolved()` to accept `axis=(z_top, z_bottom)` and pass it explicitly. If the failure persists, report it rather than reshaping the profile, because every revolved builder depends on this helper.

- [ ] **Step 4: Run the live tests to verify they pass**

Run: `$env:PYSOLIDEDGE_LIVE = "1"; python -m pytest tests/test_stdparts_live.py -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add src/pysolidedge/stdparts/builders.py tests/stdparts_expect.py tests/test_stdparts_live.py
git commit -m "Build ISO 4032 hex nuts and ISO 7089 washers"
```

---

### Task 8: ISO 8734 dowel pin and ISO 1234 split pin

**Files:**
- Modify: `src/pysolidedge/stdparts/builders.py`
- Modify: `tests/stdparts_expect.py`, `tests/test_stdparts_live.py`

**Interfaces:**
- Consumes: Task 5 helpers; `Sketch.line`, `Sketch.arc`, `Sketch.connect`, `Sketch.circle`, `Sketch.axis_of_revolution`; `KeyPoint`; `RIGHT_AXIAL_SIGN` (Task 4).
- Produces: builders `dowel_pin` (`"ISO8734"`), `split_pin` (`"ISO1234"`); expect functions `iso8734(spec)`, `iso1234(spec)`.

- [ ] **Step 1: Add expected volumes**

Append to `tests/stdparts_expect.py`:

```python
def iso8734(spec) -> tuple[tuple[float, float, float], float]:
    d, l, c = spec.dims["d"], spec.length, spec.dims["c"]
    r = d / 2
    # The end radius equals c; its removed area is c^2 (1 - pi/4), centroid
    # 0.2234 c in from the corner.
    round_loss = 2 * math.pi * (r - 0.2234 * c) * c * c * (1 - math.pi / 4)
    volume = math.pi * r * r * l - corner_loss(r, c) - round_loss
    return (d, d, l), volume


def iso1234(spec) -> tuple[tuple[float, float, float], float]:
    dw, c, l = spec.dims["dw"], spec.dims["c"], spec.length
    ring = c / 2 - dw / 4  # centerline radius of the eye
    legs_top, legs_bottom = -c / 2 - ring, -c - l
    legs = math.pi * (dw / 2) ** 2 * (legs_top - legs_bottom)
    eye = 2 * math.pi**2 * ring * (dw / 4) ** 2
    # The legs overlap the bottom of the eye by under 1 %; not subtracted.
    return (c, dw, c + l), legs + eye
```

- [ ] **Step 2: Write the failing live tests**

Append to `tests/test_stdparts_live.py`:

```python
@pytest.mark.parametrize("text", ["ISO8734 6x20", "ISO8734 2x10"])
def test_dowel_pin(se: SolidEdge, std: StandardParts, text: str) -> None:
    check_built(se, std, text, expect.iso8734)


@pytest.mark.parametrize("text", ["ISO1234 3.2x20", "ISO1234 8x63"])
def test_split_pin(se: SolidEdge, std: StandardParts, text: str) -> None:
    check_built(se, std, text, expect.iso1234)
```

Run: `$env:PYSOLIDEDGE_LIVE = "1"; python -m pytest tests/test_stdparts_live.py -v -k pin`
Expected: FAIL with `no built-in builder for this standard`.

- [ ] **Step 3: Add the builders**

In `src/pysolidedge/stdparts/builders.py`, extend the constants import to `from ..constants import FRONT_AXIAL_SIGN, RIGHT_AXIAL_SIGN, KeyPoint, Plane, Side` and append:

```python
@builder("ISO8734")
def dowel_pin(part: PartDocument, spec: FastenerSpec) -> None:
    r, l, c = mm(spec.dims["d"]) / 2, mm(spec.length), mm(spec.dims["c"])
    rr = c  # end radius
    with step(spec, "body"):
        with part.sketch(Plane.FRONT) as sk:
            sk.axis_of_revolution(axial(0.0, 0.0), axial(0.0, -l))
            chain = [(0.0, -l), (r - c, -l), (r, -l + c), (r, -rr)]
            lines = [sk.line(axial(*a), axial(*b)) for a, b in zip(chain, chain[1:])]
            # Sketch.arc is counter-clockwise from start to end in sketch
            # coordinates; on a mirrored plane the (r, z) direction flips.
            center, a, b = axial(r - rr, -rr), axial(r, -rr), axial(r - rr, 0.0)
            if FRONT_AXIAL_SIGN > 0:
                arc, arc_in, arc_out = sk.arc(center, a, b), KeyPoint.ARC_START, KeyPoint.ARC_END
            else:
                arc, arc_in, arc_out = sk.arc(center, b, a), KeyPoint.ARC_END, KeyPoint.ARC_START
            top = sk.line(axial(r - rr, 0.0), axial(0.0, 0.0))
            back = sk.line(axial(0.0, 0.0), axial(0.0, -l))
            for first, second in zip(lines, lines[1:]):
                sk.connect(first, KeyPoint.LINE_END, second, KeyPoint.LINE_START)
            sk.connect(lines[-1], KeyPoint.LINE_END, arc, arc_in)
            sk.connect(arc, arc_out, top, KeyPoint.LINE_START)
            sk.connect(top, KeyPoint.LINE_END, back, KeyPoint.LINE_START)
            sk.connect(back, KeyPoint.LINE_END, lines[0], KeyPoint.LINE_START)
        part.revolve(sk)


@builder("ISO1234")
def split_pin(part: PartDocument, spec: FastenerSpec) -> None:
    dw, c, l = mm(spec.dims["dw"]), mm(spec.dims["c"]), mm(spec.length)
    ring = c / 2 - dw / 4  # centerline radius of the eye
    zc = -c / 2  # center of the eye
    legs_top, legs_bottom = zc - ring, -c - l
    with step(spec, "legs"):
        revolved(part, [(0.0, legs_top), (dw / 2, legs_top), (dw / 2, legs_bottom), (0.0, legs_bottom)])
    with step(spec, "eye"):
        with part.sketch(Plane.RIGHT) as sk:
            y = RIGHT_AXIAL_SIGN
            sk.axis_of_revolution((-c / 2, y * zc), (c / 2, y * zc))
            sk.circle((0.0, y * (zc + ring)), dw / 4)
        part.revolve(sk)
```

- [ ] **Step 4: Run the live tests to verify they pass**

Run: `$env:PYSOLIDEDGE_LIVE = "1"; python -m pytest tests/test_stdparts_live.py -v`
Expected: all PASS. If the dowel fails with `ProfileError`, the keypoint chain is broken. Print `sk.com.Relations2d` and the element endpoints to find the gap; the order above goes bottom, chamfer, side, arc, top, axis.

- [ ] **Step 5: Commit**

```bash
git add src/pysolidedge/stdparts/builders.py tests/stdparts_expect.py tests/test_stdparts_live.py
git commit -m "Build ISO 8734 dowel pins and ISO 1234 split pins"
```

---

### Task 9: Library provider detection

**Files:**
- Modify: `src/pysolidedge/stdparts/providers.py`
- Test: `tests/test_stdparts.py`, `tests/test_stdparts_live.py`

**Interfaces:**
- Consumes: `_com.require_pywin32`, `_com.win32com` (existing).
- Produces: `LibraryProvider(dispatch: Callable[[str], Any] | None = None)`, `LibraryProvider.PROG_ID = "CADTeam.SMAP.PFCOM.PFCOM"`. `available()` is True when the COM class can be created and reports a configured database (`DBName` or `DBServer` non-empty). The result is cached after the first call. `find` and `make` return `None` (follow-up: SQL lookup and `GeneratePart`).

- [ ] **Step 1: Write the failing unit tests**

In `tests/test_stdparts.py`, replace `test_library_stub_is_unavailable` with:

```python
class FakePFCOM:
    def __init__(self, db_name=None, db_server="") -> None:
        self.DBName = db_name
        self.DBServer = db_server


def test_library_unavailable_without_database() -> None:
    lib = providers.LibraryProvider(dispatch=lambda prog_id: FakePFCOM())
    assert lib.available() is False


def test_library_available_with_database() -> None:
    seen: list[str] = []

    def dispatch(prog_id: str) -> FakePFCOM:
        seen.append(prog_id)
        return FakePFCOM(db_name="SEStdParts")

    lib = providers.LibraryProvider(dispatch=dispatch)
    assert lib.available() is True
    assert lib.available() is True
    assert seen == ["CADTeam.SMAP.PFCOM.PFCOM"]  # detected once


def test_library_unavailable_when_com_class_missing() -> None:
    def dispatch(prog_id: str) -> None:
        raise OSError("Invalid class string")

    assert providers.LibraryProvider(dispatch=dispatch).available() is False


def test_library_find_and_make_are_not_implemented_yet(tmp_path: Path) -> None:
    lib = providers.LibraryProvider(dispatch=lambda prog_id: FakePFCOM(db_name="x"))
    assert lib.find(ISO4032("M8")) is None
    assert lib.make(ISO4032("M8"), tmp_path) is None
```

Run: `python -m pytest tests/test_stdparts.py -v -k library`
Expected: FAIL with `TypeError: LibraryProvider() takes no arguments`.

- [ ] **Step 2: Implement detection**

In `src/pysolidedge/stdparts/providers.py`, add `from collections.abc import Callable` to the imports and replace `class LibraryProvider` with:

```python
def _dispatch(prog_id: str) -> Any:
    from .. import _com

    _com.require_pywin32()
    return _com.win32com.client.Dispatch(prog_id)


class LibraryProvider:
    """The Siemens Solid Edge Standard Parts library.

    v1 detects whether the library has a configured parts database. Looking a
    spec up (``SelectFromAppDB``) and generating it (``GeneratePart``) need a
    machine with a configured database and are not implemented yet, so
    ``find`` and ``make`` return None.
    """

    name = "library"
    PROG_ID = "CADTeam.SMAP.PFCOM.PFCOM"

    def __init__(self, dispatch: Callable[[str], Any] | None = None) -> None:
        self._dispatch = dispatch or _dispatch
        self._available: bool | None = None

    def available(self) -> bool:
        if self._available is None:
            self._available = self._detect()
        return self._available

    def _detect(self) -> bool:
        try:
            pf = self._dispatch(self.PROG_ID)
            return bool(pf.DBName) or bool(pf.DBServer)
        except Exception:  # noqa: BLE001 - any failure means "not available"
            return False

    def find(self, spec: FastenerSpec) -> Path | None:
        return None

    def make(self, spec: FastenerSpec, folder: Path) -> Path | None:
        return None
```

- [ ] **Step 3: Run unit tests to verify they pass**

Run: `python -m pytest tests/test_stdparts.py -v`
Expected: all PASS.

- [ ] **Step 4: Add a live detection test**

Append to `tests/test_stdparts_live.py` (move the import line into the import block at the top of the file):

```python
from pysolidedge.stdparts import LibraryProvider


def test_library_detection_runs() -> None:
    """On the dev machine no database is configured (see spec findings)."""
    available = LibraryProvider().available()
    assert isinstance(available, bool)
    if available:
        pytest.skip("Standard Parts database configured here; find/make are a follow-up")
```

Run: `$env:PYSOLIDEDGE_LIVE = "1"; python -m pytest tests/test_stdparts_live.py -v -k library`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/pysolidedge/stdparts/providers.py tests/test_stdparts.py tests/test_stdparts_live.py
git commit -m "Detect the Solid Edge Standard Parts library database"
```

---

### Task 10: Assembly placement, docs and release notes

**Files:**
- Modify: `tests/test_stdparts_live.py`
- Modify: `README.md`, `CHANGELOG.md`

**Interfaces:**
- Consumes: `StandardParts.place` (Task 3), all builders (Tasks 5–8).

- [ ] **Step 1: Write the placement live test**

Append to `tests/test_stdparts_live.py`:

```python
def test_place_into_assembly_reuses_cached_parts(se: SolidEdge, tmp_path: Path) -> None:
    std = se.standard_parts(project=tmp_path)
    asm = se.new_assembly()
    try:
        std.place(asm, "ISO4762 M8x30")
        std.place(asm, "ISO4762 M8x30", origin=(mm(20), 0.0, 0.0))
        std.place(asm, "ISO7089 M8", origin=(0.0, 0.0, -mm(8)))
        std.place(asm, "ISO4032 M8", origin=(0.0, 0.0, -mm(30)))
        counts = {Path(name).name: n for name, n in asm.bill_of_materials().items()}
        assert counts == {"ISO4762_M8x30.par": 2, "ISO7089_M8.par": 1, "ISO4032_M8.par": 1}
        assert sorted(p.name for p in std.folder.iterdir()) == [
            "ISO4032_M8.par", "ISO4762_M8x30.par", "ISO7089_M8.par",
        ]
    finally:
        asm.close()
```

- [ ] **Step 2: Run all tests**

Run: `python -m pytest -q`, then `$env:PYSOLIDEDGE_LIVE = "1"; python -m pytest tests/test_stdparts_live.py -v`
Expected: all PASS.

- [ ] **Step 3: Document it**

In `README.md`, insert this section before `## Things worth knowing`:

````markdown
## Standard parts

Metric ISO screws, nuts, washers and pins, M2–M24 coarse thread:

```python
with SolidEdge.connect() as se:
    asm = se.open("C:/proj/frame.asm")
    std = se.standard_parts(project=asm)          # parts cached in C:/proj/stdparts/
    std.place(asm, "ISO4762 M8x30")               # socket head cap screw
    std.place(asm, "ISO4032 M8", origin=(0, 0, -0.03))
    path = std.get("ISO7089 M8")                  # just the .par path
```

| Standard | Part | Spec example |
|---|---|---|
| ISO 4762 | Socket head cap screw | `ISO4762 M8x30` |
| ISO 4017 | Hex head screw (fully threaded) | `ISO4017 M8x30` |
| ISO 4026 | Set screw, flat point | `ISO4026 M8x12` |
| ISO 4032 | Hex nut | `ISO4032 M8` |
| ISO 7089 | Plain washer | `ISO7089 M8` |
| ISO 8734 | Dowel pin | `ISO8734 6x20` |
| ISO 1234 | Split pin (simplified) | `ISO1234 3.2x20` |

Sizes and lengths are in millimeters in spec strings. pysolidedge first asks the Siemens Standard
Parts library. Library lookup isn't implemented yet, so today every part is modeled by pysolidedge,
with a true helical thread, and saved once per project. Pass `source="builtin"` or
`source="library"` to choose explicitly, and `rebuild=True` to rebuild a cached part.
````

In `CHANGELOG.md`, add above `## 0.1.0`:

```markdown
## Unreleased

- Standard parts: `SolidEdge.standard_parts(project)` resolves metric ISO 4762, 4017, 4026, 4032,
  7089, 8734 and 1234 parts, M2–M24 coarse, built with modeled ISO 68-1 threads and cached in the
  project's `stdparts\` folder. Detects the Siemens Standard Parts library (lookup is a follow-up).
- `PartDocument.thread()`: helical ISO 68-1 thread cutout, external or internal.
```

- [ ] **Step 4: Commit**

```bash
git add tests/test_stdparts_live.py README.md CHANGELOG.md
git commit -m "Document standard parts and test assembly placement"
```

- [ ] **Step 5: Ask the user to spot-check the tables**

Tell the user that `src/pysolidedge/stdparts/tables.py` was typed in from the ISO standards and the unit tests only check consistency (every column present, values growing with size). Ask them to compare a few rows per table against their copies of ISO 4762, 4017, 4026, 4032, 7089, 8734 and 1234 before release.
