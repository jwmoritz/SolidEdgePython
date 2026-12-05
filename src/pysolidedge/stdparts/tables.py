"""ISO dimension tables in millimeters. Plain data: no COM, no Solid Edge.

Each row holds nominal values. ``lmin``/``lmax`` bound the lengths listed for
the size; :func:`lengths` picks them from the standard's length series.
"""

from __future__ import annotations

METRIC_SIZES: tuple[str, ...] = (
    "M2", "M2.5", "M3", "M4", "M5", "M6", "M8", "M10", "M12", "M16", "M20", "M24",
)

#: ISO 261 coarse pitch.
PITCH: dict[str, float] = {
    "M2": 0.4, "M2.5": 0.45, "M3": 0.5, "M4": 0.7, "M5": 0.8, "M6": 1.0,
    "M8": 1.25, "M10": 1.5, "M12": 1.75, "M16": 2.0, "M20": 2.5, "M24": 3.0,
}

SCREW_LENGTHS: tuple[float, ...] = (
    2, 2.5, 3, 4, 5, 6, 8, 10, 12, 16, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70,
    80, 90, 100, 110, 120, 130, 140, 150, 160, 180, 200,
)
PIN_LENGTHS: tuple[float, ...] = (
    4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 35, 40, 45, 50,
    55, 60, 65, 70, 75, 80, 85, 90, 95, 100,
)
COTTER_LENGTHS: tuple[float, ...] = (
    4, 5, 6, 8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 32, 36, 40, 45, 50, 56, 63,
    71, 80, 90, 100, 112, 125, 140, 160, 180, 200,
)


def _rows(columns: str, data: dict[str, tuple[float, ...]]) -> dict[str, dict[str, float]]:
    names = columns.split()
    return {key: dict(zip(names, values, strict=True)) for key, values in data.items()}


#: Socket head cap screw. dk head dia, k head height, s socket across flats,
#: t socket depth, b thread length.
ISO4762 = _rows("dk k s t b lmin lmax", {
    "M2": (3.8, 2, 1.5, 1.0, 16, 3, 20),
    "M2.5": (4.5, 2.5, 2, 1.1, 17, 4, 25),
    "M3": (5.5, 3, 2.5, 1.3, 18, 5, 30),
    "M4": (7, 4, 3, 2, 20, 6, 40),
    "M5": (8.5, 5, 4, 2.5, 22, 8, 50),
    "M6": (10, 6, 5, 3, 24, 10, 60),
    "M8": (13, 8, 6, 4, 28, 12, 80),
    "M10": (16, 10, 8, 5, 32, 16, 100),
    "M12": (18, 12, 10, 6, 36, 20, 120),
    "M16": (24, 16, 14, 8, 44, 25, 160),
    "M20": (30, 20, 17, 10, 52, 30, 200),
    "M24": (36, 24, 19, 12, 60, 40, 200),
})

#: Hex head screw, thread to the head. s across flats, k head height.
ISO4017 = _rows("s k lmin lmax", {
    "M2": (4, 1.4, 4, 20),
    "M2.5": (5, 1.7, 5, 25),
    "M3": (5.5, 2, 6, 30),
    "M4": (7, 2.8, 8, 40),
    "M5": (8, 3.5, 10, 50),
    "M6": (10, 4, 12, 60),
    "M8": (13, 5.3, 16, 80),
    "M10": (16, 6.4, 20, 100),
    "M12": (18, 7.5, 25, 120),
    "M16": (24, 10, 30, 150),
    "M20": (30, 12.5, 40, 150),
    "M24": (36, 15, 50, 150),
})

#: Hex socket set screw with flat point. s across flats, t socket depth,
#: dp point diameter.
ISO4026 = _rows("s t dp lmin lmax", {
    "M2": (0.9, 0.8, 1.0, 2, 10),
    "M2.5": (1.3, 1.2, 1.5, 2.5, 12),
    "M3": (1.5, 1.2, 2.0, 3, 16),
    "M4": (2, 1.5, 2.5, 4, 20),
    "M5": (2.5, 2, 3.5, 5, 25),
    "M6": (3, 2, 4, 6, 30),
    "M8": (4, 3, 5.5, 8, 40),
    "M10": (5, 4, 7, 10, 50),
    "M12": (6, 4.8, 8.5, 12, 60),
    "M16": (8, 6.4, 12, 16, 60),
    "M20": (10, 8, 15, 20, 60),
    "M24": (12, 10, 18, 25, 60),
})

#: Hex nut, style 1. s across flats, m height.
ISO4032 = _rows("s m", {
    "M2": (4, 1.6), "M2.5": (5, 2), "M3": (5.5, 2.4), "M4": (7, 3.2),
    "M5": (8, 4.7), "M6": (10, 5.2), "M8": (13, 6.8), "M10": (16, 8.4),
    "M12": (18, 10.8), "M16": (24, 14.8), "M20": (30, 18), "M24": (36, 21.5),
})

#: Plain washer, normal series. d1 hole, d2 outside diameter, h thickness.
ISO7089 = _rows("d1 d2 h", {
    "M2": (2.2, 5, 0.3), "M2.5": (2.7, 6, 0.5), "M3": (3.2, 7, 0.5),
    "M4": (4.3, 9, 0.8), "M5": (5.3, 10, 1), "M6": (6.4, 12, 1.6),
    "M8": (8.4, 16, 1.6), "M10": (10.5, 20, 2), "M12": (13, 24, 2.5),
    "M16": (17, 30, 3), "M20": (21, 37, 3), "M24": (25, 44, 4),
})

#: Hardened dowel pin, keyed by nominal diameter. c end chamfer.
ISO8734 = _rows("d c lmin lmax", {
    "2": (2, 0.35, 4, 20),
    "2.5": (2.5, 0.4, 5, 24),
    "3": (3, 0.5, 6, 30),
    "4": (4, 0.63, 8, 40),
    "5": (5, 0.8, 10, 50),
    "6": (6, 1.2, 12, 60),
    "8": (8, 1.6, 14, 80),
    "10": (10, 2, 18, 95),
    "12": (12, 2.5, 22, 100),
    "16": (16, 3, 26, 100),
    "20": (20, 3.5, 35, 100),
})

#: Split (cotter) pin, keyed by nominal (hole) diameter. dw wire diameter,
#: c eye (head) diameter.
ISO1234 = _rows("dw c lmin lmax", {
    "1.6": (1.4, 2.8, 8, 32),
    "2": (1.8, 3.6, 10, 40),
    "2.5": (2.3, 4.6, 12, 50),
    "3.2": (2.9, 5.8, 14, 63),
    "4": (3.7, 7.4, 18, 80),
    "5": (4.6, 9.2, 22, 100),
    "6.3": (5.9, 11.8, 32, 125),
    "8": (7.5, 15, 40, 160),
    "10": (9.5, 19, 45, 200),
    "13": (12.4, 24.8, 71, 200),
})


def lengths(row: dict[str, float], series: tuple[float, ...]) -> tuple[float, ...]:
    """The lengths from ``series`` that fall inside the row's ``lmin``..``lmax``."""
    return tuple(length for length in series if row["lmin"] <= length <= row["lmax"])
