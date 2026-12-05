"""Integration tests against a real Solid Edge.

Skipped unless PYSOLIDEDGE_LIVE=1. They start their own hidden Solid Edge
process and quit it afterwards; an instance you already have open is left alone.
"""

from __future__ import annotations

import math
import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from pysolidedge import FeatureError, Plane, Side, SolidEdge, TopologyQuery, ViewOrientation
from pysolidedge.part import edge_endpoints, is_parallel_to_z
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


@pytest.fixture
def block(se: SolidEdge) -> Iterator:
    part = se.new_part()
    with part.sketch(Plane.TOP) as sk:
        sk.rectangle((0, 0), (mm(100), mm(50)))
    part.extrude(sk, mm(20))
    yield part
    part.close()


def test_block_geometry_and_mass(block) -> None:
    box = block.bounding_box()
    assert box.size == pytest.approx((0.1, 0.05, 0.02))
    props = block.physical_properties(density=7850)
    assert props.volume == pytest.approx(1e-4, rel=1e-3)
    assert props.mass == pytest.approx(0.785, rel=1e-3)
    assert props.center_of_gravity == pytest.approx((0.05, 0.025, 0.01), abs=1e-6)


def test_cuts_rounds_and_chamfers(block) -> None:
    with block.sketch(Plane.TOP) as hole:
        hole.circle((mm(50), mm(25)), mm(10))
    block.cut(hole)
    with block.sketch(Plane.TOP) as slot:
        slot.slot((mm(15), mm(10)), (mm(35), mm(10)), mm(4))
    block.cut(slot, mm(5), side=Side.RIGHT)
    def corner(x: float, y: float):
        for edge in block.edges(TopologyQuery.STRAIGHT):
            (x1, y1, _), _end = edge_endpoints(edge)
            if is_parallel_to_z(edge) and (x1, y1) == pytest.approx((x, y), abs=1e-9):
                return edge
        raise AssertionError(f"no vertical edge at {(x, y)}")

    block.round([corner(0, 0), corner(mm(100), 0)], mm(2))
    block.chamfer([corner(mm(100), mm(50))], mm(1))
    assert block.feature_names() == [
        "ExtrudedProtrusion_1",
        "ExtrudedCutout_1",
        "ExtrudedCutout_2",
        "Round_1",
        "Chamfer_1",
    ]
    hole_and_slot = math.pi * mm(10) ** 2 * mm(20) + (mm(20) * mm(8) + math.pi * mm(4) ** 2) * mm(5)
    assert block.physical_properties().volume == pytest.approx(1e-4 - hole_and_slot, rel=0.01)


def test_cut_directions(block) -> None:
    with block.sketch(Plane.TOP) as hole:
        hole.rectangle((mm(40), mm(20)), (mm(60), mm(30)))
    block.cut(hole)  # through all, both directions
    assert block.physical_properties().volume == pytest.approx(1e-4 - 0.02 * 0.01 * 0.02, rel=1e-3)
    with block.sketch(Plane.TOP) as pocket:
        pocket.rectangle((mm(5), mm(5)), (mm(15), mm(15)))
    with pytest.raises(FeatureError):
        block.cut(pocket, mm(4), side=Side.LEFT)  # points away from the material
    assert block.feature_names() == ["ExtrudedProtrusion_1", "ExtrudedCutout_1"]


def test_revolve(se: SolidEdge) -> None:
    shaft = se.new_part()
    try:
        with shaft.sketch(Plane.FRONT) as sk:
            sk.axis_of_revolution((0, 0), (mm(60), 0))
            sk.polyline([(0, 0), (mm(60), 0), (mm(60), mm(10)), (mm(40), mm(10)),
                         (mm(40), mm(15)), (0, mm(15))])
        shaft.revolve(sk)
        assert shaft.bounding_box().size == pytest.approx((0.06, 0.03, 0.03), abs=1e-9)
    finally:
        shaft.close()


def test_properties_variables_and_export(block, tmp_path: Path) -> None:
    block.properties.custom["Customer"] = "ACME"
    assert block.properties.get("Customer") == "ACME"
    assert any(v == pytest.approx(0.02) for v in block.variables.query().values())
    saved = block.save_as(tmp_path / "block.par")
    assert saved.exists() and block.full_name == str(saved)
    assert block.export(tmp_path / "block.stp").stat().st_size > 0


def test_assembly_and_draft(se: SolidEdge, block, tmp_path: Path) -> None:
    part_path = block.save_as(tmp_path / "block.par")
    asm = se.new_assembly()
    try:
        asm.add(part_path)
        moved = asm.add(part_path, origin=(mm(200), 0, 0), angles=(0, 90, 0))
        assert moved.transform.origin == pytest.approx((0.2, 0, 0))
        assert moved.transform.angles == pytest.approx((0, 90, 0))
        moved.move_to((mm(250), 0, 0))
        assert moved.transform.origin == pytest.approx((0.25, 0, 0))
        assert moved.transform.angles == pytest.approx((0, 90, 0))
        assert asm.bill_of_materials() == {str(part_path): 2}
        asm_path = asm.save_as(tmp_path / "assy.asm")
    finally:
        asm.close()

    draft = se.new_draft()
    try:
        draft.add_view(part_path, scale=0.5)
        draft.add_view(part_path, orientation=ViewOrientation.ISO_TOP_FRONT_RIGHT,
                       scale=0.5, position=(0.3, 0.15))
        draft.add_view(asm_path, scale=0.25, position=(0.2, 0.08))
        assert len(draft.active_sheet.drawing_views) == 3
        draft.update_views()
        assert draft.save_pdf(tmp_path / "drawing.pdf").stat().st_size > 0
    finally:
        draft.close()
