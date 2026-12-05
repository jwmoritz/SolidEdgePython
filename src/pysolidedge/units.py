"""Unit conversion helpers.

The Solid Edge API works in database units: meters for length, radians for
angles, kilograms for mass. pysolidedge takes lengths in meters (as Solid Edge
does) and angles in degrees. Use these helpers to write lengths in the unit
you think in::

    from pysolidedge.units import mm
    part.extrude(sketch, mm(25))
"""

from __future__ import annotations

import math

MM = 0.001
CM = 0.01
INCH = 0.0254
FOOT = 0.3048


def mm(value: float) -> float:
    """Millimeters to meters."""
    return value * MM


def cm(value: float) -> float:
    """Centimeters to meters."""
    return value * CM


def inch(value: float) -> float:
    """Inches to meters."""
    return value * INCH


def foot(value: float) -> float:
    """Feet to meters."""
    return value * FOOT


def to_mm(meters: float) -> float:
    """Meters to millimeters."""
    return meters / MM


def to_inch(meters: float) -> float:
    """Meters to inches."""
    return meters / INCH


def deg(value: float) -> float:
    """Degrees to radians."""
    return math.radians(value)


def to_deg(radians: float) -> float:
    """Radians to degrees."""
    return math.degrees(radians)
