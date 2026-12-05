"""Live tests for pysolidedge.stdparts against a real Solid Edge.

Skipped unless PYSOLIDEDGE_LIVE=1. They start their own hidden Solid Edge and
quit only that process.
"""

from __future__ import annotations

import math
import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from pysolidedge import Plane, Side, SolidEdge, constants
from pysolidedge.part import thread_depth
from pysolidedge.stdparts import LibraryProvider, StandardParts, parse
from pysolidedge.units import mm

from . import stdparts_expect as expect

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


def test_thread_is_right_handed(se: SolidEdge) -> None:
    """16.25 turns from +X must end at +Y (counter-clockwise going up = right-hand)."""
    part = se.new_part()
    try:
        with part.sketch(Plane.FRONT) as sk:
            sk.axis_of_revolution((0, 0), (0, -mm(30)))
            sk.polyline([(0, 0), (mm(4), 0), (mm(4), -mm(30)), (0, -mm(30))])
        part.revolve(sk)
        pitch = mm(1.25)
        part.thread(-mm(30), -mm(30) + 16.25 * pitch, pitch, mm(8))
        points = [v.GetPointData([0.0] * 3) for v in part.body.Vertices]
        x, y, _ = max(points, key=lambda p: p[2])  # where the groove ends
        assert math.degrees(math.atan2(y, x)) == pytest.approx(90, abs=1)
    finally:
        part.close()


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


@pytest.mark.parametrize("text", ["ISO4017 M8x30", "ISO4017 M12x50"])
def test_hex_head_screw(se: SolidEdge, std: StandardParts, text: str) -> None:
    check_built(se, std, text, expect.iso4017)


@pytest.mark.parametrize("text", ["ISO4026 M8x12", "ISO4026 M5x5"])
def test_set_screw(se: SolidEdge, std: StandardParts, text: str) -> None:
    check_built(se, std, text, expect.iso4026)


@pytest.mark.parametrize("text", ["ISO4032 M8", "ISO4032 M3"])
def test_hex_nut(se: SolidEdge, std: StandardParts, text: str) -> None:
    check_built(se, std, text, expect.iso4032)


@pytest.mark.parametrize("text", ["ISO7089 M8", "ISO7089 M24"])
def test_washer(se: SolidEdge, std: StandardParts, text: str) -> None:
    check_built(se, std, text, expect.iso7089)


@pytest.mark.parametrize("text", ["ISO8734 6x20", "ISO8734 2x10"])
def test_dowel_pin(se: SolidEdge, std: StandardParts, text: str) -> None:
    check_built(se, std, text, expect.iso8734)


@pytest.mark.parametrize("text", ["ISO1234 3.2x20", "ISO1234 8x63"])
def test_split_pin(se: SolidEdge, std: StandardParts, text: str) -> None:
    check_built(se, std, text, expect.iso1234)


def test_library_detection_runs() -> None:
    """On the dev machine no database is configured (see spec findings)."""
    available = LibraryProvider().available()
    assert isinstance(available, bool)
    if available:
        pytest.skip("Standard Parts database configured here; find/make are a follow-up")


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
