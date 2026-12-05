"""Built-in models of ISO standard parts.

Geometry convention: the part axis is model Z, the top face of the part lies on
``Plane.TOP`` (z = 0) and the part extends toward -Z.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from ..exceptions import StandardPartBuildError

if TYPE_CHECKING:
    from ..part import PartDocument
    from .specs import FastenerSpec

#: Bump when a builder change alters geometry. Version N > 1 writes <stem>_vN.par.
BUILDER_VERSION = 1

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
