"""Solid Edge enum values used by pysolidedge.

Values were read from the Solid Edge 2025 type libraries (``constants.tlb``,
``part.tlb``, ``draft.tlb``). They have been stable across releases. Any
other Solid Edge constant can be passed as a plain ``int`` wherever the raw
COM API is used.
"""

from __future__ import annotations

from enum import IntEnum


class DocumentType(IntEnum):
    """``DocumentTypeConstants``: the value of ``Document.Type``."""

    PART = 1
    DRAFT = 2
    ASSEMBLY = 3
    SHEET_METAL = 4
    UNKNOWN = 5
    WELDMENT = 6
    WELDMENT_ASSEMBLY = 7
    SYNC_PART = 8
    SYNC_SHEET_METAL = 9
    SYNC_ASSEMBLY = 10
    ASSEMBLY_VIEWER = 11
    PART_VIEWER = 12
    DRAFT_VIEWER = 13


class ProgID:
    """ProgIDs passed to ``Documents.Add``."""

    APPLICATION = "SolidEdge.Application"
    PART = "SolidEdge.PartDocument"
    SHEET_METAL = "SolidEdge.SheetMetalDocument"
    ASSEMBLY = "SolidEdge.AssemblyDocument"
    DRAFT = "SolidEdge.DraftDocument"
    WELDMENT = "SolidEdge.WeldmentDocument"


class Plane(IntEnum):
    """Index of the default reference planes in ``RefPlanes`` (1-based)."""

    TOP = 1  # XY
    RIGHT = 2  # YZ
    FRONT = 3  # XZ


class ModelingMode(IntEnum):
    """``ModelingModeConstants``."""

    SYNCHRONOUS = 1
    ORDERED = 2


class Side(IntEnum):
    """Subset of ``FeaturePropertyConstants`` used for extent direction."""

    LEFT = 1  # opposite the profile plane normal
    RIGHT = 2  # along the profile plane normal
    SYMMETRIC = 3
    BOTH = 6


class FeatureProperty(IntEnum):
    """Other ``FeaturePropertyConstants`` values."""

    FINITE = 13
    THROUGH_NEXT = 14
    FROM_TO = 15
    THROUGH_ALL = 16
    THREE_SIXTY = 17
    START = 29  # igStart: helix starts at the axis start point
    END = 30  # igEnd


#: Model-Z direction of a sketch's +y axis on the FRONT (XZ) and RIGHT (YZ)
#: reference planes: +1 when sketch y points along +Z. Measured by
#: tests/test_stdparts_live.py::test_axial_signs on Solid Edge 2025.
FRONT_AXIAL_SIGN = 1
RIGHT_AXIAL_SIGN = 1


class ProfileValidation(IntEnum):
    """``ProfileValidationType``: flags passed to ``Profile.End``."""

    CLOSED = 1
    SINGLE = 4
    NO_SELF_INTERSECT = 8
    REF_AXIS_REQUIRED = 16
    NO_REF_AXIS_INTERSECT = 32
    ALLOW_NESTED = 8192
    ALLOW_POINTS = 524288


PROFILE_STATUS_VALID = 0


class FeatureStatus(IntEnum):
    """``FeatureStatusConstants``: first element of ``Feature.Status``."""

    OK = 1216476310
    FAILED = 1216476311
    WARNED = 1216476312
    SUPPRESSED = 1216476313
    ROLLED_BACK = 1216476314


class KeyPoint(IntEnum):
    """``KeypointIndexConstants`` used to connect 2D elements."""

    LINE_START = 0
    LINE_END = 1
    LINE_MIDDLE = 2
    ARC_CENTER = 0
    ARC_START = 1
    ARC_END = 2
    CIRCLE_CENTER = 0


class TopologyQuery(IntEnum):
    """``FeatureTopologyQueryTypeConstants``: argument to ``Body.Edges``/``Faces``."""

    ALL = 1
    ROUNDABLE = 2
    STRAIGHT = 3
    ELLIPSE = 4
    SPLINE = 5
    PLANE = 6
    CONE = 7
    TORUS = 8
    SPHERE = 9
    CYLINDER = 10


class ViewOrientation(IntEnum):
    """``ViewOrientationConstants`` for drawing views."""

    TOP = 1
    RIGHT = 2
    LEFT = 3
    FRONT = 4
    BOTTOM = 5
    BACK = 6
    ISO_TOP_BACK_LEFT = 7
    ISO_TOP_FRONT_LEFT = 8
    ISO_TOP_FRONT_RIGHT = 9
    ISO_TOP_BACK_RIGHT = 10
    DIMETRIC_TOP_FRONT_RIGHT = 17
    TRIMETRIC_TOP_FRONT_RIGHT = 25


class PartDrawingViewType(IntEnum):
    """``PartDrawingViewTypeConstants``."""

    DESIGNED = 0
    SIMPLIFIED = 1


class AssemblyDrawingViewType(IntEnum):
    """``AssemblyDrawingViewTypeConstants``."""

    DESIGNED = 0
    SIMPLIFIED = 1
    CONFIGURATION_SIMPLIFIED = 2


class SheetSection(IntEnum):
    """``SheetSectionTypeConstants``."""

    WORKING = 0
    BACKGROUND = 1


# HRESULTs Solid Edge returns while it is busy; calls are retried on these.
RPC_E_CALL_REJECTED = -2147418111  # 0x80010001
RPC_E_SERVERCALL_RETRYLATER = -2147417846  # 0x8001010A
RETRYABLE_HRESULTS = frozenset({RPC_E_CALL_REJECTED, RPC_E_SERVERCALL_RETRYLATER})
