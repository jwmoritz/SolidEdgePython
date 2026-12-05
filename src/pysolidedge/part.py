"""Part and sheet metal documents: sketches, features and physical properties.

All lengths are meters and all angles degrees. Use :mod:`pysolidedge.units`
to convert (``mm(10)`` is 0.01).
"""

from __future__ import annotations

import math
import warnings
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from ._com import ComError, ComObject, call, com_list, iterate, unwrap
from .constants import (
    FRONT_AXIAL_SIGN,
    PROFILE_STATUS_VALID,
    FeatureProperty,
    FeatureStatus,
    KeyPoint,
    ModelingMode,
    Plane,
    ProfileValidation,
    Side,
    TopologyQuery,
)
from .documents import Document
from .exceptions import FeatureError, ProfileError

Point2D = tuple[float, float]


class Sketch(ComObject):
    """A 2D profile on a reference plane, ready to drive a feature.

    Use it as a context manager so the profile is validated and closed::

        with part.sketch(Plane.TOP) as sk:
            sk.rectangle((0, 0), (mm(50), mm(30)))
        part.extrude(sk, mm(10))

    Coordinates are in the sketch plane's own 2D system, in meters.

    The shape helpers draw closed loops counter-clockwise, which is what Solid
    Edge expects. If you build a loop yourself from :meth:`line`/:meth:`arc`,
    draw it counter-clockwise too, or a cut will keep the inside.
    """

    def __init__(self, profile: Any, profile_set: Any) -> None:
        super().__init__(profile)
        self.profile_set = profile_set
        self.closed = False
        self.axis: Any = None

    # ------------------------------------------------------------ primitives
    def line(self, start: Point2D, end: Point2D) -> Any:
        lines = call(lambda: self.com.Lines2d)
        return call(lines.AddBy2Points, start[0], start[1], end[0], end[1], context="Adding line")

    def circle(self, center: Point2D, radius: float) -> Any:
        circles = call(lambda: self.com.Circles2d)
        return call(circles.AddByCenterRadius, center[0], center[1], radius, context="Adding circle")

    def arc(self, center: Point2D, start: Point2D, end: Point2D) -> Any:
        """Counter-clockwise arc from ``start`` to ``end`` around ``center``."""
        arcs = call(lambda: self.com.Arcs2d)
        return call(arcs.AddByCenterStartEnd, center[0], center[1], start[0], start[1],
                    end[0], end[1], context="Adding arc")

    def connect(self, first: Any, first_point: int, second: Any, second_point: int) -> Any:
        """Add a keypoint relation so two elements share an endpoint."""
        relations = call(lambda: self.com.Relations2d)
        return call(relations.AddKeypoint, unwrap(first), int(first_point),
                    unwrap(second), int(second_point), context="Connecting elements")

    def polyline(self, points: Sequence[Point2D], *, closed: bool = True) -> list[Any]:
        """Connected line segments through ``points``; closed back to the start by default."""
        if len(points) < 2:
            raise ValueError("A polyline needs at least two points.")
        pts = list(points)
        if closed and pts[0] == pts[-1]:
            pts.pop()
        if closed and _signed_area(pts) < 0:
            # Solid Edge reads a clockwise loop as "keep the inside": a cut
            # through it removes everything else. Always draw loops CCW.
            pts.reverse()
        if closed:
            pts.append(pts[0])
        lines = [self.line(a, b) for a, b in zip(pts, pts[1:])]
        for a, b in zip(lines, lines[1:]):
            self.connect(a, KeyPoint.LINE_END, b, KeyPoint.LINE_START)
        if closed and len(lines) > 1:
            self.connect(lines[-1], KeyPoint.LINE_END, lines[0], KeyPoint.LINE_START)
        return lines

    def rectangle(self, corner1: Point2D, corner2: Point2D) -> list[Any]:
        """Axis-aligned rectangle from two opposite corners."""
        (x1, y1), (x2, y2) = corner1, corner2
        if x1 == x2 or y1 == y2:
            raise ValueError("Rectangle has zero width or height.")
        return self.polyline([(x1, y1), (x2, y1), (x2, y2), (x1, y2)])

    def centered_rectangle(self, center: Point2D, width: float, height: float) -> list[Any]:
        cx, cy = center
        return self.rectangle((cx - width / 2, cy - height / 2), (cx + width / 2, cy + height / 2))

    def polygon(self, center: Point2D, radius: float, sides: int, rotation: float = 0.0) -> list[Any]:
        """Regular polygon inscribed in a circle of ``radius``; ``rotation`` in degrees."""
        if sides < 3:
            raise ValueError("A polygon needs at least three sides.")
        start = math.radians(rotation)
        pts = [
            (center[0] + radius * math.cos(start + 2 * math.pi * i / sides),
             center[1] + radius * math.sin(start + 2 * math.pi * i / sides))
            for i in range(sides)
        ]
        return self.polyline(pts)

    def slot(self, center1: Point2D, center2: Point2D, radius: float) -> list[Any]:
        """Obround slot between two arc centers."""
        (x1, y1), (x2, y2) = center1, center2
        length = math.hypot(x2 - x1, y2 - y1)
        if length == 0:
            return [self.circle(center1, radius)]
        nx, ny = -(y2 - y1) / length * radius, (x2 - x1) / length * radius
        a1, b1 = (x1 + nx, y1 + ny), (x2 + nx, y2 + ny)
        a2, b2 = (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)
        # Drawn counter-clockwise (see polyline) as top line, left arc, bottom line, right arc.
        top = self.line(b1, a1)
        left = self.arc(center1, a1, b2)
        bottom = self.line(b2, a2)
        right = self.arc(center2, a2, b1)
        self.connect(top, KeyPoint.LINE_END, left, KeyPoint.ARC_START)
        self.connect(left, KeyPoint.ARC_END, bottom, KeyPoint.LINE_START)
        self.connect(bottom, KeyPoint.LINE_END, right, KeyPoint.ARC_START)
        self.connect(right, KeyPoint.ARC_END, top, KeyPoint.LINE_START)
        return [top, left, bottom, right]

    def axis_of_revolution(self, start: Point2D, end: Point2D) -> Any:
        """Draw a line and mark it as the axis for :meth:`PartDocument.revolve`."""
        line = self.line(start, end)
        # SetAxisOfRevolution returns the RefAxis object the revolve methods expect.
        self.axis = call(self.com.SetAxisOfRevolution, line, context="Setting axis of revolution")
        return line

    # ------------------------------------------------------------ lifecycle
    def close(self, validation: int = ProfileValidation.CLOSED) -> None:
        """Validate and finish the profile. Raises :class:`ProfileError` if invalid."""
        if self.closed:
            return
        if self.axis is not None:
            validation |= ProfileValidation.REF_AXIS_REQUIRED
        status = call(self.com.End, int(validation), context="Closing profile")
        if status != PROFILE_STATUS_VALID:
            raise ProfileError(
                f"Profile is not valid (status {status}). Check that the elements form "
                "closed, non-intersecting loops."
            )
        self.closed = True

    def __enter__(self) -> Sketch:
        return self

    def __exit__(self, exc_type: Any, *exc: Any) -> None:
        if exc_type is None:
            self.close()

    def _ready(self) -> Any:
        if not self.closed:
            self.close()
        return self.com


@dataclass(frozen=True)
class PhysicalProperties:
    """Result of :meth:`PartDocument.physical_properties` (SI units)."""

    volume: float  # m^3
    area: float  # m^2
    mass: float  # kg
    density: float  # kg/m^3
    center_of_gravity: tuple[float, float, float]  # m


@dataclass(frozen=True)
class BoundingBox:
    """Axis-aligned bounding box of the model body, in meters."""

    min: tuple[float, float, float]
    max: tuple[float, float, float]

    @property
    def size(self) -> tuple[float, float, float]:
        return tuple(b - a for a, b in zip(self.min, self.max))  # type: ignore[return-value]


class PartDocument(Document):
    """A part (``.par``) document."""

    native_extensions = (".par",)

    # ------------------------------------------------------------ structure
    @property
    def modeling_mode(self) -> ModelingMode:
        return ModelingMode(call(lambda: self.com.ModelingMode))

    @modeling_mode.setter
    def modeling_mode(self, mode: ModelingMode) -> None:
        call(setattr, self.com, "ModelingMode", int(mode), context="Setting modeling mode")

    def ref_plane(self, plane: Plane | int | Any) -> Any:
        """A reference plane by :class:`Plane`, 1-based index, or COM object."""
        if isinstance(plane, int):
            return call(self.com.RefPlanes.Item, int(plane), context=f"Reference plane {plane}")
        return unwrap(plane)

    def offset_plane(self, plane: Plane | int | Any, distance: float) -> Any:
        """Create a reference plane parallel to ``plane``; negative distance flips the side."""
        side = Side.RIGHT if distance >= 0 else Side.LEFT
        ref_planes = call(lambda: self.com.RefPlanes)
        return call(ref_planes.AddParallelByDistance, self.ref_plane(plane), abs(distance),
                    int(side), context="Creating offset plane")

    @property
    def models(self) -> list[Any]:
        return list(iterate(call(lambda: self.com.Models)))

    @property
    def model(self) -> Any:
        """The first model, which holds every feature after the base feature."""
        models = call(lambda: self.com.Models)
        if call(lambda: models.Count) == 0:
            raise FeatureError("The part has no solid yet; create a base feature first.")
        return call(models.Item, 1)

    @property
    def has_body(self) -> bool:
        return call(lambda: self.com.Models.Count) > 0

    @property
    def body(self) -> Any:
        return call(lambda: self.model.Body)

    def features(self) -> list[Any]:
        """Every feature in the model, in creation order."""
        if not self.has_body:
            return []
        return list(iterate(call(lambda: self.model.Features)))

    def feature_names(self) -> list[str]:
        return [call(lambda f=f: f.Name) for f in self.features()]

    # ------------------------------------------------------------ sketching
    def sketch(self, plane: Plane | int | Any = Plane.TOP) -> Sketch:
        """Start a new sketch on a reference plane (or planar face)."""
        profile_sets = call(lambda: self.com.ProfileSets)
        profile_set = call(profile_sets.Add, context="Creating profile set")
        profiles = call(lambda: profile_set.Profiles)
        profile = call(profiles.Add, self.ref_plane(plane), context="Creating profile")
        return Sketch(profile, profile_set)

    # ------------------------------------------------------------- features
    def extrude(self, sketch: Sketch, distance: float, *, side: Side = Side.RIGHT) -> Any:
        """Add material by extruding ``sketch``.

        ``side`` is :attr:`Side.RIGHT` (along the plane normal), :attr:`Side.LEFT`
        or :attr:`Side.SYMMETRIC`. The first solid feature becomes the base feature.
        """
        _positive(distance, "distance")
        profiles = com_list([sketch._ready()])
        if not self.has_body:
            models = call(lambda: self.com.Models)
            model = call(models.AddFiniteExtrudedProtrusion, 1, profiles, int(side), distance,
                         context="Creating base extrusion")
            return _checked(call(lambda: model.ExtrudedProtrusions.Item(1)), "extrude")
        protrusions = call(lambda: self.model.ExtrudedProtrusions)
        return _checked(call(protrusions.AddFiniteMulti, 1, profiles, int(side), distance,
                             context="Creating extrusion"), "extrude")

    def cut(
        self, sketch: Sketch, distance: float | None = None, *, side: Side | None = None
    ) -> Any:
        """Remove material by extruding ``sketch``.

        ``distance=None`` cuts through all, by default in both directions.
        A finite cut goes along the plane normal (:attr:`Side.RIGHT`) by default;
        pass ``side=Side.LEFT`` to cut the other way or ``Side.SYMMETRIC`` for both.
        Raises :class:`FeatureError` if the cut removes no material.
        """
        self._require_body("cut")
        profiles = com_list([sketch._ready()])
        cutouts = call(lambda: self.model.ExtrudedCutouts)
        if distance is None:
            through_side = Side.BOTH if side is None else side
            return _checked(call(cutouts.AddThroughAllMulti, 1, profiles, int(through_side),
                                 context="Creating through-all cutout"), "cut")
        _positive(distance, "distance")
        finite_side = Side.RIGHT if side is None else side
        return _checked(call(cutouts.AddFiniteMulti, 1, profiles, int(finite_side), distance,
                             context="Creating cutout"), "cut")

    def revolve(self, sketch: Sketch, angle: float = 360.0, *, side: Side = Side.RIGHT) -> Any:
        """Revolve ``sketch`` around its axis (see :meth:`Sketch.axis_of_revolution`)."""
        if sketch.axis is None:
            raise ProfileError("Call sketch.axis_of_revolution(...) before revolving.")
        profile = sketch._ready()
        radians = math.radians(angle)
        if not self.has_body:
            models = call(lambda: self.com.Models)
            model = call(models.AddFiniteRevolvedProtrusion, 1, com_list([profile]),
                         sketch.axis, int(side), radians, context="Creating base revolve")
            return _checked(call(lambda: model.RevolvedProtrusions.Item(1)), "revolve")
        revolves = call(lambda: self.model.RevolvedProtrusions)
        return _checked(call(revolves.AddFinite, profile, sketch.axis, int(side), int(side),
                             radians, context="Creating revolve"), "revolve")

    def revolve_cut(self, sketch: Sketch, angle: float = 360.0, *, side: Side = Side.RIGHT) -> Any:
        """Remove material by revolving ``sketch`` around its axis."""
        self._require_body("revolve_cut")
        if sketch.axis is None:
            raise ProfileError("Call sketch.axis_of_revolution(...) before revolving.")
        profiles = com_list([sketch._ready()])
        cutouts = call(lambda: self.model.RevolvedCutouts)
        return _checked(call(cutouts.AddFiniteMulti, 1, profiles, sketch.axis, int(side),
                             math.radians(angle), context="Creating revolved cutout"),
                        "revolve_cut")

    def round(self, edges: Iterable[Any], radius: float) -> Any:
        """Constant-radius round (fillet) on ``edges``."""
        self._require_body("round")
        _positive(radius, "radius")
        edge_list = [unwrap(e) for e in edges]
        if not edge_list:
            raise FeatureError("round() needs at least one edge.")
        rounds = call(lambda: self.model.Rounds)
        return _checked(call(rounds.Add, len(edge_list), edge_list,
                             [float(radius)] * len(edge_list), context="Creating round"), "round")

    def chamfer(self, edges: Iterable[Any], setback: float) -> Any:
        """Equal-setback chamfer on ``edges``."""
        self._require_body("chamfer")
        _positive(setback, "setback")
        edge_list = [unwrap(e) for e in edges]
        if not edge_list:
            raise FeatureError("chamfer() needs at least one edge.")
        chamfers = call(lambda: self.model.Chamfers)
        return _checked(call(chamfers.AddEqualSetback, len(edge_list), edge_list, setback,
                             context="Creating chamfer"), "chamfer")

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

    # ------------------------------------------------------------- topology
    def edges(self, query: TopologyQuery = TopologyQuery.ALL) -> list[Any]:
        return list(iterate(call(self.body.Edges, int(query), context="Querying edges")))

    def faces(self, query: TopologyQuery = TopologyQuery.ALL) -> list[Any]:
        return list(iterate(call(self.body.Faces, int(query), context="Querying faces")))

    def bounding_box(self) -> BoundingBox:
        """Tight axis-aligned box around the body (meters).

        Uses ``GetExactRange``: ``GetRange`` is only an estimate and can be
        too large around spline faces such as helical threads.
        """
        low, high = call(self.body.GetExactRange, [0.0] * 3, [0.0] * 3,
                         context="Reading body range")
        return BoundingBox(tuple(low), tuple(high))  # type: ignore[arg-type]

    def physical_properties(self, density: float = 7850.0, accuracy: float = 0.001) -> PhysicalProperties:
        """Volume, area, mass and center of gravity for ``density`` in kg/m^3 (steel default)."""
        result = call(self.model.ComputePhysicalPropertiesWithSpecifiedDensity, density, accuracy,
                      context="Computing physical properties")
        volume, area, mass, cog = result[0], result[1], result[2], result[3]
        return PhysicalProperties(volume=volume, area=area, mass=mass, density=density,
                                  center_of_gravity=tuple(cog))  # type: ignore[arg-type]

    def _require_body(self, op: str) -> None:
        if not self.has_body:
            raise FeatureError(f"{op}() needs an existing solid; create a base feature first.")


class SheetMetalDocument(PartDocument):
    """A sheet metal (``.psm``) document. Part-style features work the same way."""

    native_extensions = (".psm",)


def edge_endpoints(edge: Any) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """Start and end point of a model edge, in meters."""
    start, end = call(unwrap(edge).GetEndPoints, [0.0] * 3, [0.0] * 3, context="Reading edge")
    return tuple(start), tuple(end)  # type: ignore[return-value]


def is_parallel_to_z(edge: Any, tolerance: float = 1e-9) -> bool:
    """True for a straight edge running along Z (e.g. the vertical edges of a plate)."""
    (x1, y1, _), (x2, y2, _) = edge_endpoints(edge)
    return abs(x1 - x2) < tolerance and abs(y1 - y2) < tolerance


def _signed_area(points: Sequence[Point2D]) -> float:
    """Shoelace area: positive for a counter-clockwise loop."""
    return 0.5 * sum(
        x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(points, [*points[1:], points[0]])
    )


def thread_depth(pitch: float) -> float:
    """ISO 68-1 basic thread depth 5H/8, with H = sqrt(3)/2 * pitch."""
    return 5 * math.sqrt(3) / 16 * pitch


def feature_status(feature: Any) -> FeatureStatus:
    """Status of a feature. Solid Edge raises on ``Status`` for some failed features."""
    try:
        raw = unwrap(feature).Status
    except ComError:
        return FeatureStatus.FAILED
    if isinstance(raw, tuple):
        raw = raw[0]
    try:
        return FeatureStatus(raw)
    except ValueError:
        return FeatureStatus.OK


_FAILURE_HINTS = {
    "cut": "Check the direction (side) and that the profile overlaps the body.",
    "extrude": "Check the direction (side) and the profile.",
    "revolve": "Check that the axis does not cross the profile.",
    "revolve_cut": "Check that the axis does not cross the profile and it overlaps the body.",
    "round": "The edges may be gone already or the radius too large.",
    "chamfer": "The edges may be gone already or the setback too large.",
    "thread": "Check that the thread lies on the body and the pitch suits the diameter.",
}


def _checked(feature: Any, op: str) -> Any:
    """Raise FeatureError (and delete the feature) if Solid Edge reports it failed."""
    status = feature_status(feature)
    if status == FeatureStatus.FAILED:
        try:
            feature.Delete()
            removed = " The failed feature was removed."
        except Exception:  # noqa: BLE001
            removed = " The failed feature is still in the tree."
        raise FeatureError(
            f"{op}() failed in Solid Edge. {_FAILURE_HINTS.get(op, '')}{removed}"
        )
    if status == FeatureStatus.WARNED:
        warnings.warn(f"{op}() created a feature with warnings", stacklevel=3)
    return feature


def _positive(value: float, name: str) -> None:
    if not value > 0:
        raise ValueError(f"{name} must be positive, got {value!r}")


__all__ = [
    "BoundingBox",
    "PartDocument",
    "PhysicalProperties",
    "SheetMetalDocument",
    "Sketch",
    "edge_endpoints",
    "is_parallel_to_z",
    "thread_depth",
]
