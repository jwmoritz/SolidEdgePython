"""Exception types raised by pysolidedge."""

from __future__ import annotations


class SolidEdgeError(Exception):
    """Base class for every error raised by pysolidedge.

    When the error comes from a COM call, ``hresult`` holds the HRESULT and
    ``source``/``description`` hold whatever Solid Edge reported.
    """

    def __init__(
        self,
        message: str,
        *,
        hresult: int | None = None,
        source: str | None = None,
        description: str | None = None,
    ) -> None:
        super().__init__(message)
        self.hresult = hresult
        self.source = source
        self.description = description


class NotConnectedError(SolidEdgeError):
    """Solid Edge is not running, or could not be started."""


class DocumentError(SolidEdgeError):
    """A document could not be created, opened, saved or found."""


class ProfileError(SolidEdgeError):
    """A sketch profile failed validation (e.g. it is not closed)."""


class FeatureError(SolidEdgeError):
    """Solid Edge failed to create or edit a feature."""


class StandardPartError(SolidEdgeError):
    """A standard part could not be resolved, found or built."""


class UnknownStandardError(StandardPartError):
    """A spec names a standard pysolidedge does not know."""


class InvalidSizeError(StandardPartError):
    """A size or length is not listed for the standard."""


class StandardPartBuildError(StandardPartError):
    """A built-in builder failed; the unsaved part was closed."""

    def __init__(self, spec: object, feature: str, detail: str = "") -> None:
        title = getattr(spec, "title", repr(spec))
        message = f"Building {title} failed at {feature}"
        if detail:
            message += f": {detail}"
        super().__init__(message)
        self.spec = spec
        self.feature = feature
