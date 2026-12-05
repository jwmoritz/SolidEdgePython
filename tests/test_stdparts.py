"""Unit tests for pysolidedge.stdparts (no Solid Edge needed)."""

from __future__ import annotations

import logging
import math
from pathlib import Path

import pytest

from pysolidedge.constants import FRONT_AXIAL_SIGN, FeatureProperty, Plane, Side
from pysolidedge.exceptions import (
    InvalidSizeError,
    SolidEdgeError,
    StandardPartBuildError,
    StandardPartError,
    UnknownStandardError,
)
from pysolidedge.part import PartDocument, Sketch, thread_depth
from pysolidedge.stdparts import (
    ISO1234,
    ISO4032,
    ISO4762,
    ISO7089,
    ISO8734,
    StandardParts,
    builders,
    providers,
    specs,
    tables,
)

from .fakes import Recorder
from .test_unit import FakeFeature, FakePart, FakeProfile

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


def test_bounding_box_uses_exact_range() -> None:
    """GetRange is loose around helical (thread) faces; GetExactRange is tight."""
    raw = FakePart()
    raw.Models.items.append(raw.model)
    raw.model.Body = Recorder("body", {
        "GetRange": lambda lo, hi: ((0, 0, -0.0305), (1, 1, 0)),
        "GetExactRange": lambda lo, hi: ((0, 0, -0.03), (1, 1, 0)),
    })
    box = PartDocument(raw).bounding_box()
    assert box.min == (0, 0, -0.03)
