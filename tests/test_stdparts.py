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
from pysolidedge.stdparts import ISO1234, ISO4032, ISO4762, ISO7089, ISO8734, specs, tables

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
