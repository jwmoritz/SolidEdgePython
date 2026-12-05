"""Build a mounting plate, export it, place two in an assembly and make a drawing.

Run:  python examples/bracket.py [output_folder]
"""

from __future__ import annotations

import sys
from pathlib import Path

from pysolidedge import Plane, SolidEdge, TopologyQuery, ViewOrientation
from pysolidedge.part import is_parallel_to_z
from pysolidedge.units import mm, to_mm

out = Path(sys.argv[1] if len(sys.argv) > 1 else "output").resolve()
out.mkdir(parents=True, exist_ok=True)

with SolidEdge.connect() as se, se.batch():
    # --- part --------------------------------------------------------------
    plate = se.new_part()
    with plate.sketch(Plane.TOP) as outline:
        outline.rectangle((0, 0), (mm(120), mm(80)))
    plate.extrude(outline, mm(8))

    for x, y in [(15, 15), (105, 15), (15, 65), (105, 65)]:
        with plate.sketch(Plane.TOP) as hole:
            hole.circle((mm(x), mm(y)), mm(4.5))
        plate.cut(hole)  # through all

    with plate.sketch(Plane.TOP) as slot:
        slot.slot((mm(40), mm(40)), (mm(80), mm(40)), mm(6))
    plate.cut(slot)

    corners = [e for e in plate.edges(TopologyQuery.STRAIGHT) if is_parallel_to_z(e)]
    plate.round(corners, mm(3))  # the four vertical corner edges

    plate.properties.custom["Material"] = "S235"
    plate.properties.custom["Drawn by"] = "pysolidedge"

    mass = plate.physical_properties(density=7850)
    print(f"Plate: {mass.mass:.3f} kg, volume {mass.volume * 1e9:,.0f} mm^3")
    print("Size (mm):", tuple(round(to_mm(v), 2) for v in plate.bounding_box().size))

    plate_path = plate.save_as(out / "plate.par")
    plate.export(out / "plate.stp")

    # --- assembly ------------------------------------------------------------
    asm = se.new_assembly()
    asm.add(plate_path)
    asm.add(plate_path, origin=(0, 0, mm(50)), angles=(0, 0, 90))
    asm_path = asm.save_as(out / "stack.asm")

    # --- drawing -------------------------------------------------------------
    drawing = se.new_draft()
    drawing.add_view(plate_path, orientation=ViewOrientation.TOP, scale=1, position=(0.10, 0.18))
    drawing.add_view(plate_path, orientation=ViewOrientation.ISO_TOP_FRONT_RIGHT, scale=1,
                     position=(0.30, 0.18))
    drawing.add_view(asm_path, orientation=ViewOrientation.ISO_TOP_FRONT_RIGHT, scale=0.5,
                     position=(0.20, 0.07))
    drawing.save_as(out / "plate.dft")
    drawing.save_pdf(out / "plate.pdf")

    for doc in (drawing, asm, plate):
        doc.close()

print("Wrote files to", out)
