"""In-process idempotency lock.

Deduplicates retried mutating requests by key (e.g. an ``Idempotency-Key`` header
or ``(channel, message_id)``). The first call's result is cached and replayed for
any retry of the same key, so a network retry never creates a duplicate.
"""

from __future__ import annotations

from typing import Any, Callable


class IdempotencyGuard:
    def __init__(self) -> None:
        self._cache: dict[str, Any] = {}

    def seen(self, key: str) -> bool:
        return key in self._cache

    def get(self, key: str) -> Any | None:
        return self._cache.get(key)

    def remember(self, key: str, value: Any) -> Any:
        self._cache[key] = value
        return value

    def run_once(self, key: str, fn: Callable[[], Any]) -> Any:
        """Return the cached result for ``key``, else run ``fn`` and cache it."""
        if key in self._cache:
            return self._cache[key]
        return self.remember(key, fn())


__all__ = ["IdempotencyGuard"]
