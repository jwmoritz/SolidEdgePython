"""Document wrappers shared by every document type."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ._com import ComObject, call
from .constants import DocumentType
from .exceptions import DocumentError, SolidEdgeError
from .properties import Properties
from .variables import Variables


class Document(ComObject):
    """Behaviour common to part, sheet metal, assembly and draft documents."""

    #: File extensions this document type saves natively.
    native_extensions: tuple[str, ...] = ()

    @property
    def name(self) -> str:
        return call(lambda: self.com.Name)

    @property
    def full_name(self) -> str:
        """Absolute file path, or an empty string for an unsaved document."""
        return call(lambda: self.com.FullName)

    @property
    def path(self) -> Path | None:
        full = self.full_name
        return Path(full) if full else None

    @property
    def type(self) -> DocumentType:
        raw = call(lambda: self.com.Type)
        try:
            return DocumentType(raw)
        except ValueError:
            return DocumentType.UNKNOWN

    @property
    def dirty(self) -> bool:
        """True when the document has unsaved changes."""
        return bool(call(lambda: self.com.Dirty))

    @property
    def read_only(self) -> bool:
        return bool(call(lambda: self.com.ReadOnly))

    @property
    def properties(self) -> Properties:
        return Properties(call(lambda: self.com.Properties))

    @property
    def variables(self) -> Variables:
        return Variables(call(lambda: self.com.Variables))

    def activate(self) -> None:
        call(self.com.Activate, context=f"Activating {self.name}")

    def save(self) -> None:
        """Save in place. The document must already have a file name."""
        if not self.full_name:
            raise DocumentError("Document has never been saved; use save_as(path).")
        call(self.com.Save, context=f"Saving {self.name}")

    def save_as(self, path: str | os.PathLike[str]) -> Path:
        """Save under a new name. The document now refers to the new file."""
        target = _absolute(path)
        call(self.com.SaveAs, str(target), context=f"Saving {self.name} as {target}")
        return target

    def save_copy_as(self, path: str | os.PathLike[str]) -> Path:
        """Write a copy to ``path``; the open document keeps its name.

        Solid Edge picks the format from the extension, so this is also how
        to export (``.stp``, ``.igs``, ``.x_t``, ``.stl``, ``.pdf``, ``.dxf`` ...).
        """
        target = _absolute(path)
        call(self.com.SaveCopyAs, str(target), context=f"Exporting {self.name} to {target}")
        if not target.exists():
            raise DocumentError(f"Solid Edge reported success but {target} was not written.")
        return target

    export = save_copy_as

    def close(self, save: bool = False) -> None:
        """Close the document, discarding changes unless ``save`` is true."""
        call(self.com.Close, bool(save), context=f"Closing {self.name}")

    def __enter__(self) -> Document:
        return self

    def __exit__(self, *exc: Any) -> None:
        try:
            self.close(save=False)
        except SolidEdgeError:
            pass

    def __repr__(self) -> str:
        try:
            label = self.full_name or self.name
        except SolidEdgeError:
            label = "?"
        return f"<{type(self).__name__} {label!r}>"


def _absolute(path: str | os.PathLike[str]) -> Path:
    target = Path(path).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def wrap_document(com_document: Any) -> Document:
    """Wrap a raw document in the right :class:`Document` subclass."""
    from .assembly import AssemblyDocument
    from .draft import DraftDocument
    from .part import PartDocument, SheetMetalDocument

    doc_type = call(lambda: com_document.Type)
    cls: type[Document]
    if doc_type in (DocumentType.PART, DocumentType.SYNC_PART):
        cls = PartDocument
    elif doc_type in (DocumentType.SHEET_METAL, DocumentType.SYNC_SHEET_METAL):
        cls = SheetMetalDocument
    elif doc_type in (
        DocumentType.ASSEMBLY,
        DocumentType.SYNC_ASSEMBLY,
        DocumentType.WELDMENT_ASSEMBLY,
    ):
        cls = AssemblyDocument
    elif doc_type == DocumentType.DRAFT:
        cls = DraftDocument
    else:
        cls = Document
    return cls(com_document)
