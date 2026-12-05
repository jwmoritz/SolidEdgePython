"""Connecting to Solid Edge and managing documents."""

from __future__ import annotations

import contextlib
import os
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import _com
from ._com import ComError, ComObject, call, iterate, require_pywin32
from .constants import ModelingMode, ProgID
from .documents import Document, wrap_document
from .exceptions import DocumentError, NotConnectedError

if TYPE_CHECKING:
    from .assembly import AssemblyDocument
    from .draft import DraftDocument
    from .part import PartDocument, SheetMetalDocument
    from .stdparts import StandardParts


class SolidEdge(ComObject):
    """A connection to a running Solid Edge instance.

    Typical use::

        with SolidEdge.connect() as se:
            part = se.new_part()
            ...

    Leaving the ``with`` block quits Solid Edge only if this connection
    started it (see ``quit_on_exit``).
    """

    def __init__(self, com_app: Any, *, started: bool = False) -> None:
        super().__init__(com_app)
        #: True when this object launched the Solid Edge process.
        self.started = started
        #: Quit Solid Edge when the ``with`` block exits. Defaults to ``started``.
        self.quit_on_exit = started

    # ------------------------------------------------------------------ connect
    @classmethod
    def attach(cls) -> SolidEdge:
        """Attach to a running Solid Edge; raise if none is running."""
        require_pywin32()
        try:
            app = _com.win32com.client.GetActiveObject(ProgID.APPLICATION)
        except ComError as exc:
            raise NotConnectedError("Solid Edge is not running.") from exc
        return cls(app)

    @classmethod
    def launch(cls, *, visible: bool = True) -> SolidEdge:
        """Start a new Solid Edge process (even if one is already running)."""
        require_pywin32()
        try:
            app = _com.win32com.client.DispatchEx(ProgID.APPLICATION)
        except ComError as exc:
            raise NotConnectedError(
                "Could not start Solid Edge. Is it installed and licensed?"
            ) from exc
        se = cls(app, started=True)
        se.visible = visible
        return se

    @classmethod
    def connect(cls, *, start: bool = True, visible: bool = True) -> SolidEdge:
        """Attach to a running Solid Edge, or start one if ``start`` is true."""
        try:
            return cls.attach()
        except NotConnectedError:
            if not start:
                raise
        return cls.launch(visible=visible)

    def __enter__(self) -> SolidEdge:
        return self

    def __exit__(self, *exc: Any) -> None:
        if self.quit_on_exit:
            self.quit()

    def quit(self, *, discard_changes: bool = True) -> None:
        """Quit Solid Edge. Open documents are closed without saving by default."""
        if discard_changes:
            for doc in self.documents:
                with contextlib.suppress(Exception):
                    doc.close(save=False)
        with contextlib.suppress(ComError):
            self.com.Quit()

    # --------------------------------------------------------------- settings
    @property
    def version(self) -> str:
        return call(lambda: self.com.Version)

    @property
    def visible(self) -> bool:
        return bool(call(lambda: self.com.Visible))

    @visible.setter
    def visible(self, value: bool) -> None:
        call(setattr, self.com, "Visible", bool(value))

    @property
    def display_alerts(self) -> bool:
        return bool(call(lambda: self.com.DisplayAlerts))

    @display_alerts.setter
    def display_alerts(self, value: bool) -> None:
        call(setattr, self.com, "DisplayAlerts", bool(value))

    @contextlib.contextmanager
    def batch(self, *, screen_updating: bool = False, interactive: bool = False) -> Iterator[None]:
        """Speed up scripted work: delay recompute, freeze the screen, suppress alerts.

        The previous settings are restored on exit, even after an error.
        """
        names = ("DelayCompute", "ScreenUpdating", "Interactive", "DisplayAlerts")
        saved = {n: call(getattr, self.com, n) for n in names}
        try:
            call(setattr, self.com, "DelayCompute", True)
            call(setattr, self.com, "ScreenUpdating", screen_updating)
            call(setattr, self.com, "Interactive", interactive)
            call(setattr, self.com, "DisplayAlerts", False)
            yield
        finally:
            for name, value in saved.items():
                with contextlib.suppress(Exception):
                    call(setattr, self.com, name, value)

    # -------------------------------------------------------------- documents
    @property
    def documents(self) -> list[Document]:
        return [wrap_document(d) for d in iterate(call(lambda: self.com.Documents))]

    @property
    def active_document(self) -> Document | None:
        try:
            doc = self.com.ActiveDocument
        except ComError:
            return None
        return wrap_document(doc) if doc is not None else None

    def _add(self, prog_id: str, template: str | os.PathLike[str] | None) -> Any:
        documents = call(lambda: self.com.Documents)
        if template is not None:
            template_path = Path(template).resolve()
            if not template_path.exists():
                raise DocumentError(f"Template not found: {template_path}")
            return call(documents.Add, prog_id, str(template_path),
                        context=f"Creating {prog_id} from {template_path}")
        return call(documents.Add, prog_id, context=f"Creating {prog_id}")

    def new_part(
        self,
        template: str | os.PathLike[str] | None = None,
        *,
        modeling_mode: ModelingMode | None = ModelingMode.ORDERED,
    ) -> PartDocument:
        """Create a part document.

        The feature methods of :class:`PartDocument` build ordered features, so
        new parts are switched to ordered mode unless ``modeling_mode`` is None.
        """
        from .part import PartDocument

        doc = PartDocument(self._add(ProgID.PART, template))
        if modeling_mode is not None:
            doc.modeling_mode = modeling_mode
        return doc

    def new_sheet_metal(
        self,
        template: str | os.PathLike[str] | None = None,
        *,
        modeling_mode: ModelingMode | None = ModelingMode.ORDERED,
    ) -> SheetMetalDocument:
        from .part import SheetMetalDocument

        doc = SheetMetalDocument(self._add(ProgID.SHEET_METAL, template))
        if modeling_mode is not None:
            doc.modeling_mode = modeling_mode
        return doc

    def new_assembly(self, template: str | os.PathLike[str] | None = None) -> AssemblyDocument:
        from .assembly import AssemblyDocument

        return AssemblyDocument(self._add(ProgID.ASSEMBLY, template))

    def new_draft(self, template: str | os.PathLike[str] | None = None) -> DraftDocument:
        from .draft import DraftDocument

        return DraftDocument(self._add(ProgID.DRAFT, template))

    def open(self, path: str | os.PathLike[str]) -> Document:
        """Open a document (``.par``, ``.psm``, ``.asm``, ``.dft``, or an importable format)."""
        file = Path(path).expanduser().resolve()
        if not file.exists():
            raise DocumentError(f"File not found: {file}")
        documents = call(lambda: self.com.Documents)
        return wrap_document(call(documents.Open, str(file), context=f"Opening {file}"))

    def find_document(self, path: str | os.PathLike[str]) -> Document | None:
        """Return the already-open document for ``path``, if any."""
        wanted = os.path.normcase(str(Path(path).resolve()))
        for doc in self.documents:
            full = doc.full_name
            if full and os.path.normcase(full) == wanted:
                return doc
        return None

    def close_all(self, *, save: bool = False) -> None:
        for doc in self.documents:
            doc.close(save=save)

    def standard_parts(self, project: Document | str | os.PathLike[str]) -> StandardParts:
        """Standard parts for ``project`` (a saved document or a folder).

        Built parts are cached in ``<project folder>/stdparts``.
        """
        from .stdparts import StandardParts

        return StandardParts(self, project)

    def __repr__(self) -> str:
        try:
            return f"<SolidEdge {self.version}>"
        except Exception:  # noqa: BLE001
            return "<SolidEdge (disconnected)>"
