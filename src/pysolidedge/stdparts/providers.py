"""Where standard part files come from: the Siemens library or our own builders."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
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


def _dispatch(prog_id: str) -> Any:
    from .. import _com

    _com.require_pywin32()
    return _com.win32com.client.Dispatch(prog_id)


class LibraryProvider:
    """The Siemens Solid Edge Standard Parts library.

    v1 detects whether the library has a configured parts database. Looking a
    spec up (``SelectFromAppDB``) and generating it (``GeneratePart``) need a
    machine with a configured database and are not implemented yet, so
    ``find`` and ``make`` return None.
    """

    name = "library"
    PROG_ID = "CADTeam.SMAP.PFCOM.PFCOM"

    def __init__(self, dispatch: Callable[[str], Any] | None = None) -> None:
        self._dispatch = dispatch or _dispatch
        self._available: bool | None = None

    def available(self) -> bool:
        if self._available is None:
            self._available = self._detect()
        return self._available

    def _detect(self) -> bool:
        try:
            pf = self._dispatch(self.PROG_ID)
            return bool(pf.DBName) or bool(pf.DBServer)
        except Exception:  # noqa: BLE001 - any failure means "not available"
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
