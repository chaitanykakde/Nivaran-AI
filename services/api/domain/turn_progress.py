"""Report the stage of a running intake turn to whoever is waiting for it."""

from collections.abc import Callable
from contextvars import ContextVar

_listener: ContextVar[Callable[[str], None] | None] = ContextVar("intake_progress", default=None)


def listen(callback: Callable[[str], None]) -> None:
    _listener.set(callback)


def report_progress(stage: str) -> None:
    callback = _listener.get()
    if callback is not None:
        callback(stage)
