"""Unit tests that run without Solid Edge, using fake COM objects."""

from __future__ import annotations

import math

import pytest

from pysolidedge import _com
from pysolidedge.constants import RPC_E_CALL_REJECTED, DocumentType, FeatureStatus, KeyPoint, Side
from pysolidedge.documents import Document, wrap_document
from pysolidedge.exceptions import FeatureError, ProfileError, SolidEdgeError
from pysolidedge.part import PartDocument, Sketch
from pysolidedge.properties import PropertySet, Properties
from pysolidedge.units import deg, inch, mm, to_deg, to_mm
from pysolidedge.variables import Variables

from .fakes import (
    FakeCollection,
    FakeProperties,
    FakePropertySet,
    FakeVariable,
    Recorder,
)


def com_error(hresult: int, description: str = "boom") -> BaseException:
    return _com.ComError(hresult, "COM failure", (0, "Solid Edge", description, None, 0, hresult), None)


# --------------------------------------------------------------------- units
def test_units_round_trip() -> None:
    assert mm(25) == pytest.approx(0.025)
    assert inch(1) == pytest.approx(0.0254)
    assert to_mm(0.025) == pytest.approx(25)
    assert deg(180) == pytest.approx(math.pi)
    assert to_deg(math.pi / 2) == pytest.approx(90)


# ----------------------------------------------------------------------- COM
def test_call_retries_while_busy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_com, "_RETRY_DELAY", 0)
    attempts = []

    def flaky() -> str:
        attempts.append(1)
        if len(attempts) < 3:
            raise com_error(RPC_E_CALL_REJECTED)
        return "done"

    assert _com.call(flaky) == "done"
    assert len(attempts) == 3


def test_call_translates_errors() -> None:
    def broken() -> None:
        raise com_error(-2147024809, "The parameter is incorrect")

    with pytest.raises(SolidEdgeError) as info:
        _com.call(broken, context="Saving")
    assert "Saving: The parameter is incorrect" in str(info.value)
    assert "0x80070057" in str(info.value)
    assert info.value.hresult == -2147024809


def test_com_object_falls_through_to_raw_object() -> None:
    raw = Recorder(returns={"Thing": 42})
    wrapper = _com.ComObject(raw)
    assert wrapper.com is raw
    assert wrapper.Thing() == 42


def test_com_object_does_not_mask_property_errors() -> None:
    class Broken(_com.ComObject):
        @property
        def value(self) -> int:
            raise AttributeError("inner failure")

    with pytest.raises(AttributeError, match="inner failure"):
        Broken(Recorder()).value  # noqa: B018


def test_iterate_is_one_based() -> None:
    assert list(_com.iterate(FakeCollection(["a", "b", "c"]))) == ["a", "b", "c"]


# ---------------------------------------------------------------- documents
class FakeDoc:
    def __init__(self, doc_type: int) -> None:
        self.Type = doc_type


@pytest.mark.parametrize(
    ("doc_type", "expected"),
    [
        (DocumentType.PART, "PartDocument"),
        (DocumentType.SHEET_METAL, "SheetMetalDocument"),
        (DocumentType.ASSEMBLY, "AssemblyDocument"),
        (DocumentType.DRAFT, "DraftDocument"),
        (DocumentType.PART_VIEWER, "Document"),
    ],
)
def test_wrap_document_picks_class(doc_type: int, expected: str) -> None:
    assert type(wrap_document(FakeDoc(doc_type))).__name__ == expected


def test_save_without_name_raises() -> None:
    raw = Recorder()
    raw.FullName = ""
    raw.Name = "Part1"
    with pytest.raises(SolidEdgeError, match="never been saved"):
        Document(raw).save()


# --------------------------------------------------------------- properties
def make_properties() -> Properties:
    sets = FakeProperties(
        [
            FakePropertySet("SummaryInformation", {"Title": "Bracket"}),
            FakePropertySet("Custom", {"Customer": "ACME"}),
        ]
    )
    return Properties(sets)


def test_property_set_behaves_like_dict() -> None:
    custom = make_properties().custom
    assert isinstance(custom, PropertySet)
    assert custom["Customer"] == "ACME"
    custom["Customer"] = "Globex"
    custom["Rev"] = "B"
    assert dict(custom) == {"Customer": "Globex", "Rev": "B"}
    del custom["Rev"]
    assert "Rev" not in custom
    with pytest.raises(KeyError):
        custom["missing"]  # noqa: B018


def test_properties_search_and_dump() -> None:
    props = make_properties()
    assert props.get("Title") == "Bracket"
    assert props.get("Nope", "default") == "default"
    assert props.to_dict() == {
        "SummaryInformation": {"Title": "Bracket"},
        "Custom": {"Customer": "ACME"},
    }


# ---------------------------------------------------------------- variables
class FakeVariables:
    def __init__(self) -> None:
        self.vars = {"Length": FakeVariable("Length", 0.1)}
        self.edits: list[tuple[str, str]] = []

    def Translate(self, name: str) -> FakeVariable:  # noqa: N802
        if name not in self.vars:
            raise com_error(-2147024809)
        return self.vars[name]

    def Edit(self, name: str, formula: str) -> None:  # noqa: N802
        self.edits.append((name, formula))

    def Query(self, pattern: str) -> FakeCollection:  # noqa: N802
        return FakeCollection(list(self.vars.values()))


def test_variables_get_set() -> None:
    raw = FakeVariables()
    variables = Variables(raw)
    assert variables["Length"] == 0.1
    variables["Length"] = 0.2
    assert raw.vars["Length"].Value == 0.2
    variables["Length"] = "Width * 2"
    assert raw.edits == [("Length", "Width * 2")]
    assert "Length" in variables and "Nope" not in variables
    with pytest.raises(KeyError):
        variables["Nope"]  # noqa: B018
    assert variables.query() == {"Length": 0.2}


# ------------------------------------------------------------------ sketches
class FakeProfile:
    def __init__(self, end_status: int = 0) -> None:
        self.Lines2d = Recorder("lines", {"AddBy2Points": lambda *a: ("line", a)})
        self.Arcs2d = Recorder("arcs", {"AddByCenterStartEnd": lambda *a: ("arc", a)})
        self.Circles2d = Recorder("circles", {"AddByCenterRadius": lambda *a: ("circle", a)})
        self.Relations2d = Recorder("relations")
        self.end_status = end_status
        self.ended_with: int | None = None

    def End(self, flags: int) -> int:  # noqa: N802
        self.ended_with = flags
        return self.end_status

    def SetAxisOfRevolution(self, line: object) -> str:  # noqa: N802
        return "ref-axis"


def test_rectangle_is_closed_loop_of_connected_lines() -> None:
    profile = FakeProfile()
    sketch = Sketch(profile, None)
    lines = sketch.rectangle((0, 0), (2, 1))
    assert [args for _, args in lines] == [(0, 0, 2, 0), (2, 0, 2, 1), (2, 1, 0, 1), (0, 1, 0, 0)]
    relations = profile.Relations2d.calls
    assert len(relations) == 4
    assert all(r[1][1] == KeyPoint.LINE_END and r[1][3] == KeyPoint.LINE_START for r in relations)


def test_polygon_vertices_lie_on_circle() -> None:
    sketch = Sketch(FakeProfile(), None)
    lines = sketch.polygon((0, 0), 1.0, 6)
    assert len(lines) == 6
    for _, (x1, y1, _x2, _y2) in lines:
        assert math.hypot(x1, y1) == pytest.approx(1.0)


def test_slot_arcs_close_the_loop() -> None:
    profile = FakeProfile()
    elements = Sketch(profile, None).slot((0, 0), (4, 0), 1)
    kinds = [kind for kind, _ in elements]
    assert kinds == ["line", "arc", "line", "arc"]
    top, left_arc, bottom, right_arc = (args for _, args in elements)
    assert top == (4, 1, 0, 1)  # counter-clockwise: right to left along the top
    assert left_arc == (0, 0, 0, 1, 0, -1)  # center, start, end
    assert bottom == (0, -1, 4, -1)
    assert right_arc == (4, 0, 4, -1, 4, 1)
    assert len(profile.Relations2d.calls) == 4


def test_clockwise_polyline_is_redrawn_counter_clockwise() -> None:
    lines = Sketch(FakeProfile(), None).polyline([(0, 0), (0, 1), (1, 1), (1, 0)])
    starts = [(args[0], args[1]) for _, args in lines]
    assert starts == [(1, 0), (1, 1), (0, 1), (0, 0)]
    assert lines[-1][1][2:] == (1, 0)  # closes back to the first point


def test_close_raises_on_invalid_profile() -> None:
    sketch = Sketch(FakeProfile(end_status=-1), None)
    sketch.line((0, 0), (1, 0))
    with pytest.raises(ProfileError):
        sketch.close()


def test_context_manager_closes_and_axis_adds_flag() -> None:
    profile = FakeProfile()
    with Sketch(profile, None) as sketch:
        sketch.axis_of_revolution((0, 0), (1, 0))
    assert sketch.closed
    assert sketch.axis == "ref-axis"
    assert profile.ended_with == 1 | 16  # CLOSED | REF_AXIS_REQUIRED


# ----------------------------------------------------------------- features
class FakeFeature:
    def __init__(self, name: str, status: int = FeatureStatus.OK) -> None:
        self.name = name
        self._status = status
        self.deleted = False

    @property
    def Status(self) -> tuple[int, None]:  # noqa: N802
        if self._status == FeatureStatus.FAILED:
            raise com_error(-2147467259)
        return (self._status, None)

    def Delete(self) -> None:  # noqa: N802
        self.deleted = True

    def __eq__(self, other: object) -> bool:
        return other == self.name

    __hash__ = None  # type: ignore[assignment]


class FakePart:
    def __init__(self) -> None:
        self.model = Recorder("model")
        self.cut_feature = FakeFeature("cut")
        self.model.ExtrudedCutouts = Recorder(
            "cutouts",
            {"AddThroughAllMulti": self.cut_feature, "AddFiniteMulti": self.cut_feature},
        )
        self.Models = FakeCollection()
        self.Models.AddFiniteExtrudedProtrusion = self._add_base
        self.base_args: tuple | None = None

    def _add_base(self, *args: object) -> Recorder:
        self.base_args = args
        self.Models.items.append(self.model)
        self.model.ExtrudedProtrusions = FakeCollection([FakeFeature("base")])
        return self.model


def closed_sketch() -> Sketch:
    sketch = Sketch(FakeProfile(), None)
    sketch.closed = True
    return sketch


def test_first_extrude_creates_base_feature_then_adds() -> None:
    raw = FakePart()
    part = PartDocument(raw)
    assert part.extrude(closed_sketch(), 0.01) == "base"
    assert raw.base_args is not None and raw.base_args[0] == 1 and raw.base_args[2:] == (Side.RIGHT, 0.01)
    raw.model.ExtrudedProtrusions = Recorder("protrusions", {"AddFiniteMulti": FakeFeature("second")})
    assert part.extrude(closed_sketch(), 0.02, side=Side.SYMMETRIC) == "second"


def test_cut_needs_body_and_defaults_to_through_all() -> None:
    raw = FakePart()
    part = PartDocument(raw)
    with pytest.raises(FeatureError):
        part.cut(closed_sketch())
    raw.Models.items.append(raw.model)
    assert part.cut(closed_sketch()) == "cut"
    name, args = raw.model.ExtrudedCutouts.calls[0]
    assert name == "AddThroughAllMulti" and args[2] == Side.BOTH
    part.cut(closed_sketch(), 0.005)
    name, args = raw.model.ExtrudedCutouts.calls[1]
    assert name == "AddFiniteMulti" and args[2:] == (Side.RIGHT, 0.005)


def test_failed_feature_raises_and_is_removed() -> None:
    raw = FakePart()
    raw.Models.items.append(raw.model)
    raw.cut_feature._status = FeatureStatus.FAILED
    with pytest.raises(FeatureError, match="was removed"):
        PartDocument(raw).cut(closed_sketch(), side=Side.LEFT)
    assert raw.cut_feature.deleted


def test_warned_feature_warns() -> None:
    raw = FakePart()
    raw.Models.items.append(raw.model)
    raw.cut_feature._status = FeatureStatus.WARNED
    with pytest.warns(UserWarning, match="warnings"):
        PartDocument(raw).cut(closed_sketch())


def test_revolve_requires_axis() -> None:
    with pytest.raises(ProfileError, match="axis_of_revolution"):
        PartDocument(FakePart()).revolve(closed_sketch())


def test_extrude_rejects_non_positive_distance() -> None:
    with pytest.raises(ValueError):
        PartDocument(FakePart()).extrude(closed_sketch(), 0)
