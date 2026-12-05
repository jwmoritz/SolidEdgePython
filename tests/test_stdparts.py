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
