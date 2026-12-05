"""pysolidedge: a Pythonic wrapper around the Solid Edge COM API.

Quick start::

    from pysolidedge import SolidEdge, Plane
    from pysolidedge.units import mm

    with SolidEdge.connect() as se:
        part = se.new_part()
        with part.sketch(Plane.TOP) as sk:
            sk.rectangle((0, 0), (mm(100), mm(50)))
        part.extrude(sk, mm(20))
        part.save_as("block.par")

Every wrapper exposes the raw COM object as ``.com`` for anything not covered.
"""

from ._com import com_thread
from .application import SolidEdge
from .assembly import AssemblyDocument, Occurrence, Transform
from .constants import (
    DocumentType,
    ModelingMode,
    Plane,
    Side,
    TopologyQuery,
    ViewOrientation,
)
from .documents import Document
from .draft import DraftDocument, Sheet
from .exceptions import (
    DocumentError,
    FeatureError,
    InvalidSizeError,
    NotConnectedError,
    ProfileError,
    SolidEdgeError,
    StandardPartBuildError,
    StandardPartError,
    UnknownStandardError,
)
from .part import BoundingBox, PartDocument, PhysicalProperties, SheetMetalDocument, Sketch

__version__ = "0.1.0"

__all__ = [
    "AssemblyDocument",
    "BoundingBox",
    "Document",
    "DocumentError",
    "DocumentType",
    "DraftDocument",
    "FeatureError",
    "InvalidSizeError",
    "ModelingMode",
    "NotConnectedError",
    "Occurrence",
    "PartDocument",
    "PhysicalProperties",
    "Plane",
    "ProfileError",
    "Sheet",
    "SheetMetalDocument",
    "Side",
    "Sketch",
    "SolidEdge",
    "SolidEdgeError",
    "StandardPartBuildError",
    "StandardPartError",
    "TopologyQuery",
    "Transform",
    "UnknownStandardError",
    "ViewOrientation",
    "com_thread",
]
