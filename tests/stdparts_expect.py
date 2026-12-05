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


def thread_loss_along(d: float, p: float, z0: float, z1: float, radius, n: int = 400) -> float:
    """External groove loss from z0 to z1 where the part's outer radius is ``radius(z)``.

    Where a chamfer has already removed part of the groove zone, only the groove
    material still inside the part counts (numeric integration).
    """
    h = thread_depth(p)
    r1, a, b = d / 2 - h, p / 4, 7 * p / 8
    dz = (z1 - z0) / n
    total = 0.0
    for i in range(n):
        outer = min(radius(z0 + (i + 0.5) * dz), d / 2)
        if outer <= r1:
            continue
        steps = 60
        dr = (outer - r1) / steps
        ring = sum(
            2 * math.pi * (r1 + (k + 0.5) * dr) * (a + (b - a) * (k + 0.5) * dr / h) * dr
            for k in range(steps)
        )
        total += ring / p * dz
    return total


def chamfered_radius(d: float, bottom: float, top: float, bottom_chamfer: float,
                     top_chamfer: float = 0.0):
    """Outer radius along a shank from ``bottom`` to ``top`` with 45-degree end chamfers."""

    def radius(z: float) -> float:
        if z < bottom + bottom_chamfer:
            return d / 2 - (bottom + bottom_chamfer - z)
        if z > top - top_chamfer:
            return d / 2 - (z - (top - top_chamfer))
        return d / 2

    return radius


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
        - thread_loss_along(d, p, tip, tip + thread_len,
                            chamfered_radius(d, tip, -k, thread_depth(p)))
    )
    return (dk, dk, k + l), volume


def iso4017(spec) -> tuple[tuple[float, float, float], float]:
    d, p, l = spec.nominal_diameter, spec.pitch, spec.length
    s, k = spec.dims["s"], spec.dims["k"]
    volume = (
        hex_area(s) * k
        - hex_chamfer_loss(s)
        + math.pi * (d / 2) ** 2 * l
        - corner_loss(d / 2, thread_depth(p))
        - thread_loss_along(d, p, -k - l, -k - p,
                            chamfered_radius(d, -k - l, -k, thread_depth(p)))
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
        - thread_loss_along(d, p, -l, 0.0,
                            chamfered_radius(d, -l, 0.0, (d - dp) / 2, thread_depth(p)))
    )
    return (d, d, l), volume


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
