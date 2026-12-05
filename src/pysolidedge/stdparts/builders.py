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

from ..constants import FRONT_AXIAL_SIGN, RIGHT_AXIAL_SIGN, KeyPoint, Plane, Side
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
