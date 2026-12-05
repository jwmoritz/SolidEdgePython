"""Metric ISO standard parts: screws, nuts, washers and pins.

    std = se.standard_parts(project=assembly)
    std.place(assembly, "ISO4762 M8x30")
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..exceptions import StandardPartError
from .providers import BuiltinProvider, LibraryProvider, Provider
from .specs import (
    ISO1234,
    ISO4017,
    ISO4026,
    ISO4032,
    ISO4762,
    ISO7089,
    ISO8734,
    FastenerSpec,
    as_spec,
    parse,
)

if TYPE_CHECKING:
    from ..assembly import Occurrence

log = logging.getLogger("pysolidedge.stdparts")

SOURCES = ("auto", "library", "builtin")


class StandardParts:
    """Resolve standard parts: Siemens library first, then the project cache, then build."""

    def __init__(
        self,
        se: Any,
        project: Any,
        *,
        library: Provider | None = None,
        builtin: Any = None,
    ) -> None:
        self.se = se
        self.folder = _project_folder(project) / "stdparts"
        self.library = library if library is not None else LibraryProvider()
        self.builtin = builtin if builtin is not None else BuiltinProvider(se)
        self._library_checked = False

    def get(
        self, spec: str | FastenerSpec, *, source: str = "auto", rebuild: bool = False
    ) -> Path:
        """Path to the ``.par`` for ``spec``, building it if needed."""
        if source not in SOURCES:
            raise ValueError(f"source must be one of {SOURCES}, got {source!r}")
        spec = as_spec(spec)
        if source in ("auto", "library"):
            found = self._from_library(spec, required=source == "library")
            if found is not None:
                return found
        cached = self.builtin.path_for(spec, self.folder)
        if cached.exists() and not rebuild:
            return cached
        return self.builtin.make(spec, self.folder)

    def place(
        self,
        assembly: Any,
        spec: str | FastenerSpec,
        origin: tuple[float, float, float] | None = None,
        angles: tuple[float, float, float] = (0.0, 0.0, 0.0),
        *,
        source: str = "auto",
    ) -> Occurrence:
        """Resolve ``spec`` and add it to ``assembly`` (origin in meters, angles in degrees)."""
        return assembly.add(self.get(spec, source=source), origin, angles)

    def _from_library(self, spec: FastenerSpec, *, required: bool) -> Path | None:
        if not self.library.available():
            if required:
                raise StandardPartError(
                    "The Solid Edge Standard Parts library is not available on this machine."
                )
            if not self._library_checked:
                log.debug("Solid Edge Standard Parts library not available; building parts.")
                self._library_checked = True
            return None
        try:
            found = self.library.find(spec) or self.library.make(spec, self.folder)
        except Exception as exc:
            if required:
                raise
            log.warning("Standard Parts library failed for %s (%s); building it instead.",
                        spec.title, exc)
            return None
        if found is None and required:
            raise StandardPartError(f"{spec.title} is not in the Solid Edge Standard Parts library.")
        return found


def _project_folder(project: Any) -> Path:
    if isinstance(project, (str, os.PathLike)):
        return Path(project).expanduser().resolve()
    path = getattr(project, "path", None)
    if path is None:
        raise StandardPartError(
            "The project document has no file yet. Save the document, or pass a folder."
        )
    return Path(path).parent


__all__ = [
    "ISO1234",
    "ISO4017",
    "ISO4026",
    "ISO4032",
    "ISO4762",
    "ISO7089",
    "ISO8734",
    "BuiltinProvider",
    "FastenerSpec",
    "LibraryProvider",
    "StandardParts",
    "parse",
]
