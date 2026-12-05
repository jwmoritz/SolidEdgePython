"""Low-level COM plumbing: error translation, busy-retry, arrays, collections."""

from __future__ import annotations

import contextlib
import functools
import time
from collections.abc import Callable, Iterator
from typing import Any, TypeVar

from .constants import RETRYABLE_HRESULTS
from .exceptions import SolidEdgeError

try:  # pywin32 is Windows-only; keep the package importable elsewhere for docs/tests.
    import pythoncom
    import pywintypes
    import win32com.client
    import win32com.client.dynamic

    ComError: type[BaseException] = pywintypes.com_error
except ImportError:  # pragma: no cover - exercised only off Windows
    pythoncom = None  # type: ignore[assignment]
    pywintypes = None  # type: ignore[assignment]
    win32com = None  # type: ignore[assignment]

    class ComError(Exception):  # type: ignore[no-redef]
        """Stand-in so ``except ComError`` works without pywin32."""


T = TypeVar("T")

#: How long to keep retrying a call that Solid Edge rejected because it was busy.
RETRY_TIMEOUT = 30.0
_RETRY_DELAY = 0.1


def require_pywin32() -> None:
    if win32com is None:
        raise SolidEdgeError(
            "pywin32 is not installed. pysolidedge needs Windows and `pip install pywin32`."
        )


def to_solid_edge_error(exc: BaseException, context: str = "") -> SolidEdgeError:
    """Convert a ``pywintypes.com_error`` into a :class:`SolidEdgeError`."""
    args = getattr(exc, "args", ())
    hresult = args[0] if len(args) > 0 else None
    text = args[1] if len(args) > 1 else str(exc)
    excepinfo = args[2] if len(args) > 2 else None
    source = description = None
    if excepinfo:
        source = excepinfo[1]
        description = excepinfo[2]
        if len(excepinfo) > 5 and excepinfo[5]:
            hresult = excepinfo[5]
    detail = description or text
    message = f"{context}: {detail}" if context else str(detail)
    if hresult is not None:
        message += f" (HRESULT 0x{hresult & 0xFFFFFFFF:08X})"
    return SolidEdgeError(message, hresult=hresult, source=source, description=description)


def _is_retryable(exc: BaseException) -> bool:
    args = getattr(exc, "args", ())
    return bool(args) and args[0] in RETRYABLE_HRESULTS


def call(func: Callable[..., T], *args: Any, context: str = "", **kwargs: Any) -> T:
    """Call a COM method, retrying while Solid Edge reports it is busy.

    COM errors are re-raised as :class:`SolidEdgeError`.
    """
    deadline = time.monotonic() + RETRY_TIMEOUT
    while True:
        try:
            return func(*args, **kwargs)
        except ComError as exc:
            if _is_retryable(exc) and time.monotonic() < deadline:
                time.sleep(_RETRY_DELAY)
                continue
            raise to_solid_edge_error(exc, context) from exc


def com_errors(context: str) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Decorator: translate COM errors raised inside ``func`` into SolidEdgeError."""

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> T:
            try:
                return func(*args, **kwargs)
            except ComError as exc:
                raise to_solid_edge_error(exc, context) from exc

        return wrapper

    return decorator


def com_list(items: list[Any]) -> list[Any]:
    """Unwrap a sequence of wrappers for a ``SAFEARRAY`` argument.

    pywin32 marshals a plain list of COM objects or floats to the SAFEARRAY
    Solid Edge expects; explicit ``VARIANT`` wrappers are rejected by some methods.
    """
    return [unwrap(i) for i in items]


def late(obj: Any) -> Any:
    """Return a late-bound (``IDispatch``) view of ``obj``.

    pywin32's generated early-bound classes occasionally wrap a Solid Edge
    object with a same-named class from another type library (for example the
    draft ``Sheet``). Late binding asks the live object for its type instead.
    """
    if win32com is None or obj is None:
        return obj
    ole = getattr(obj, "_oleobj_", obj)
    return win32com.client.dynamic.Dispatch(ole)


def unwrap(obj: Any) -> Any:
    """Return the raw COM object behind a :class:`ComObject` (or ``obj`` itself)."""
    return obj.com if isinstance(obj, ComObject) else obj


def iterate(collection: Any) -> Iterator[Any]:
    """Iterate a 1-based Solid Edge collection via ``Count``/``Item``."""
    count = call(lambda: collection.Count)
    for index in range(1, count + 1):
        yield call(collection.Item, index)


@contextlib.contextmanager
def com_thread() -> Iterator[None]:
    """Initialise COM for the current thread.

    The main thread is initialised by pywin32 automatically. Wrap code that
    talks to Solid Edge from a worker thread in this context manager.
    """
    require_pywin32()
    pythoncom.CoInitialize()
    try:
        yield
    finally:
        pythoncom.CoUninitialize()


class ComObject:
    """Thin wrapper around a Solid Edge COM object.

    The raw object is always available as :attr:`com`, and attribute lookups
    that the wrapper does not define fall through to it, so anything in the
    Solid Edge API stays reachable::

        part.com.Models.Count      # explicit
        part.Models.Count          # same thing via fall-through
    """

    __slots__ = ("_com",)

    def __init__(self, com_object: Any) -> None:
        object.__setattr__(self, "_com", com_object)

    @property
    def com(self) -> Any:
        """The underlying ``win32com`` dispatch object."""
        return self._com

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        if any(name in klass.__dict__ for klass in type(self).__mro__):
            # A property of the wrapper raised AttributeError; surface that
            # error instead of silently falling through to the COM object.
            return object.__getattribute__(self, name)
        return getattr(self._com, name)

    def __eq__(self, other: object) -> bool:
        if isinstance(other, ComObject):
            return self._com == other._com
        return NotImplemented

    def __hash__(self) -> int:
        return id(self._com)

    def __repr__(self) -> str:
        return f"<{type(self).__name__}>"
