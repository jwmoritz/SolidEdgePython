"""Where standard part files come from: the Siemens library or our own builders."""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from ..exceptions import StandardPartError
from . import builders

if TYPE_CHECKING:
    from .specs import FastenerSpec


class Provider(Protocol):
    name: str

    def available(self) -> bool: ...

    def find(self, spec: FastenerSpec) -> Path | None: ...

    def make(self, spec: FastenerSpec, folder: Path) -> Path | None: ...


def file_name(spec: FastenerSpec, version: int = builders.BUILDER_VERSION) -> str:
    """Cache file name: ``<stem>.par`` for version 1, ``<stem>_v<N>.par`` after."""
    return f"{spec.stem}.par" if version == 1 else f"{spec.stem}_v{version}.par"


class LibraryProvider:
    """The Siemens Solid Edge Standard Parts library (stub; see Task 9)."""

    name = "library"

    def available(self) -> bool:
        return False

    def find(self, spec: FastenerSpec) -> Path | None:
        return None

    def make(self, spec: FastenerSpec, folder: Path) -> Path | None:
        return None


class BuiltinProvider:
    """Models parts with pysolidedge and saves them into the cache folder."""

    name = "builtin"

    def __init__(self, se: Any) -> None:
        self.se = se

    def available(self) -> bool:
        return True

    def find(self, spec: FastenerSpec) -> Path | None:
        return None

    def path_for(self, spec: FastenerSpec, folder: Path) -> Path:
        return folder / file_name(spec)

    def make(self, spec: FastenerSpec, folder: Path) -> Path:
        folder.mkdir(parents=True, exist_ok=True)
        path = self.path_for(spec, folder)
        if path.exists():
            try:
                path.unlink()
            except OSError as exc:
                raise StandardPartError(
                    f"Cannot rebuild {path}: the file is in use. Close the documents that use it."
                ) from exc
        part = self.se.new_part()
        try:
            builders.build(part, spec)
            builders.apply_metadata(self.se, part, spec)
            part.save_as(path)
        except BaseException:
            with contextlib.suppress(Exception):
                part.close(save=False)
            with contextlib.suppress(OSError):
                path.unlink(missing_ok=True)
            raise
        part.close(save=False)
        return path
