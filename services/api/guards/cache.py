"""Tiny TTL cache for de-duplicating identical requests (avoids repeat LLM calls)."""

from __future__ import annotations

import time
from typing import Any


class TTLCache:
    def __init__(self, ttl: float = 300.0, maxsize: int = 1000) -> None:
        self.ttl = ttl
        self.maxsize = maxsize
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        item = self._store.get(key)
        if item is None:
            return None
        ts, value = item
        if time.monotonic() - ts > self.ttl:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any) -> None:
        if len(self._store) >= self.maxsize and key not in self._store:
            oldest = min(self._store, key=lambda k: self._store[k][0])
            self._store.pop(oldest, None)
        self._store[key] = (time.monotonic(), value)


__all__ = ["TTLCache"]
