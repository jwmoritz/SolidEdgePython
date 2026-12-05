"""Draft (drawing) documents: sheets and model views."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from ._com import ComObject, call, iterate, late
from .constants import (
    AssemblyDrawingViewType,
    PartDrawingViewType,
    SheetSection,
    ViewOrientation,
)
from .documents import Document
from .exceptions import DocumentError


class Sheet(ComObject):
    """One drawing sheet."""

    def __init__(self, com_object: Any) -> None:
        super().__init__(late(com_object))

    @property
    def name(self) -> str:
        return call(lambda: self.com.Name)

    @name.setter
    def name(self, value: str) -> None:
        call(setattr, self.com, "Name", value)

    @property
    def drawing_views(self) -> list[Any]:
        return [late(v) for v in iterate(late(call(lambda: self.com.DrawingViews)))]

    def activate(self) -> None:
        call(self.com.Activate, context=f"Activating sheet {self.name}")

    def __repr__(self) -> str:
        return f"<Sheet {self.name!r}>"


class DraftDocument(Document):
    """A draft (``.dft``) document."""

    native_extensions = (".dft",)

    @property
    def sheets(self) -> list[Sheet]:
        """Working sheets (background sheets are excluded)."""
        return [
            Sheet(s)
            for s in iterate(call(lambda: self.com.Sheets))
            if call(lambda s=s: s.SectionType) == SheetSection.WORKING
        ]

    @property
    def active_sheet(self) -> Sheet:
        return Sheet(call(lambda: self.com.ActiveSheet))

    def add_sheet(self, name: str | None = None) -> Sheet:
        sheets = call(lambda: self.com.Sheets)
        com = call(sheets.AddSheet, context="Adding sheet") if name is None else \
            call(sheets.AddSheet, name, context=f"Adding sheet {name!r}")
        return Sheet(com)

    def add_view(
        self,
        model_path: str | os.PathLike[str],
        *,
        orientation: ViewOrientation = ViewOrientation.FRONT,
        scale: float = 1.0,
        position: tuple[float, float] = (0.15, 0.15),
        sheet: Sheet | None = None,
    ) -> Any:
        """Place a view of a part, sheet metal or assembly file.

        ``position`` is the view center on the sheet, in meters from the
        lower-left corner.
        """
        file = Path(model_path).expanduser().resolve()
        if not file.exists():
            raise DocumentError(f"Model file not found: {file}")
        if sheet is not None:
            sheet.activate()
        links = call(lambda: self.com.ModelLinks)
        link = call(links.Add, str(file), context=f"Linking {file.name}")
        views = late(call(lambda: self.active_sheet.com.DrawingViews))
        x, y = position
        if file.suffix.lower() == ".asm":
            return call(views.AddAssemblyView, link, int(orientation), scale, x, y,
                        int(AssemblyDrawingViewType.DESIGNED), context="Adding assembly view")
        return call(views.AddPartView, link, int(orientation), scale, x, y,
                    int(PartDrawingViewType.DESIGNED), context="Adding part view")

    def update_views(self) -> None:
        """Bring out-of-date drawing views up to date."""
        for sheet in self.sheets:
            for view in sheet.drawing_views:
                call(view.Update, context="Updating drawing view")

    def save_pdf(self, path: str | os.PathLike[str]) -> Path:
        target = Path(path)
        if target.suffix.lower() != ".pdf":
            target = target.with_suffix(".pdf")
        return self.save_copy_as(target)


__all__ = ["DraftDocument", "Sheet"]
