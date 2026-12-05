"""Assembly documents and their occurrences (components)."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path

from ._com import ComObject, call, iterate
from .documents import Document
from .exceptions import DocumentError

Vector3 = tuple[float, float, float]


@dataclass(frozen=True)
class Transform:
    """Placement of an occurrence: origin in meters, rotation angles in degrees."""

    origin: Vector3 = (0.0, 0.0, 0.0)
    angles: Vector3 = (0.0, 0.0, 0.0)


class Occurrence(ComObject):
    """One component placed in an assembly."""

    @property
    def name(self) -> str:
        return call(lambda: self.com.Name)

    @property
    def file_name(self) -> str:
        return call(lambda: self.com.OccurrenceFileName)

    @property
    def visible(self) -> bool:
        return bool(call(lambda: self.com.Visible))

    @visible.setter
    def visible(self, value: bool) -> None:
        call(setattr, self.com, "Visible", bool(value))

    @property
    def document(self) -> Document:
        """The part or sub-assembly document this occurrence refers to."""
        from .documents import wrap_document

        return wrap_document(call(lambda: self.com.OccurrenceDocument))

    @property
    def transform(self) -> Transform:
        ox, oy, oz, ax, ay, az = call(self.com.GetTransform, context=f"Reading {self.name} transform")
        return Transform((ox, oy, oz), (math.degrees(ax), math.degrees(ay), math.degrees(az)))

    @transform.setter
    def transform(self, value: Transform) -> None:
        self.move_to(value.origin, value.angles)

    def move_to(self, origin: Vector3, angles: Vector3 | None = None) -> None:
        """Place the occurrence absolutely; ``angles=None`` keeps the current rotation.

        Grounded or constrained occurrences may not move.
        """
        if angles is None:
            angles = self.transform.angles
        rad = [math.radians(a) for a in angles]
        call(self.com.PutTransform, *origin, *rad, context=f"Moving {self.name}")

    def delete(self) -> None:
        call(self.com.Delete, context=f"Deleting {self.name}")

    def __repr__(self) -> str:
        return f"<Occurrence {self.name!r}>"


class AssemblyDocument(Document):
    """An assembly (``.asm``) document."""

    native_extensions = (".asm",)

    @property
    def occurrences(self) -> list[Occurrence]:
        return [Occurrence(o) for o in iterate(call(lambda: self.com.Occurrences))]

    def occurrence(self, name: str) -> Occurrence:
        for occ in self.occurrences:
            if occ.name == name:
                return occ
        raise KeyError(name)

    def add(
        self,
        path: str | os.PathLike[str],
        origin: Vector3 | None = None,
        angles: Vector3 = (0.0, 0.0, 0.0),
    ) -> Occurrence:
        """Place a part or sub-assembly file.

        With no ``origin`` the component is placed at the assembly origin.
        ``origin`` is in meters and ``angles`` (about X, Y, Z) in degrees.
        """
        file = Path(path).expanduser().resolve()
        if not file.exists():
            raise DocumentError(f"Component file not found: {file}")
        occurrences = call(lambda: self.com.Occurrences)
        if origin is None and angles == (0.0, 0.0, 0.0):
            com = call(occurrences.AddByFilename, str(file), context=f"Adding {file.name}")
        else:
            ox, oy, oz = origin or (0.0, 0.0, 0.0)
            ax, ay, az = (math.radians(a) for a in angles)
            com = call(occurrences.AddWithTransform, str(file), ox, oy, oz, ax, ay, az,
                       context=f"Adding {file.name}")
        return Occurrence(com)

    def bill_of_materials(self) -> dict[str, int]:
        """Top-level component files and how many times each is used."""
        counts: dict[str, int] = {}
        for occ in self.occurrences:
            counts[occ.file_name] = counts.get(occ.file_name, 0) + 1
        return counts


__all__ = ["AssemblyDocument", "Occurrence", "Transform"]
