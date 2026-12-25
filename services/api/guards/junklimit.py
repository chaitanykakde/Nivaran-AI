"""Block repeated junk / greeting spam so it cannot keep hitting the intake agent.

After JUNK_STRIKE_LIMIT unwanted turns from one client IP, start/reply/analyze
are refused for JUNK_BLOCK_MINUTES. The client is told the limit is exhausted
and to try later — no countdown is returned.
"""

from __future__ import annotations

import os
import time
from collections import defaultdict

from nivaran_contracts.validation import validate_complaint_text

JUNK_LIMIT_MESSAGE = "Your limit is exhausted. Please try after some time."


class JunkLimiter:
    def __init__(
        self,
        strikes: int | None = None,
        block_seconds: int | None = None,
    ) -> None:
        self.strikes = strikes if strikes is not None else int(os.environ.get("JUNK_STRIKE_LIMIT", "6"))
        minutes = int(os.environ.get("JUNK_BLOCK_MINUTES", "15"))
        self.block_seconds = block_seconds if block_seconds is not None else minutes * 60
        self._junk: dict[str, int] = defaultdict(int)
        self._blocked_until: dict[str, float] = {}

    def is_blocked(self, ip: str) -> bool:
        until = self._blocked_until.get(ip, 0)
        if until and time.monotonic() < until:
            return True
        if until:
            self._blocked_until.pop(ip, None)
            self._junk.pop(ip, None)
        return False

    def record_junk(self, ip: str) -> bool:
        """Count one unwanted turn. Returns True when the client is now blocked."""
        if self.is_blocked(ip):
            return True
        self._junk[ip] += 1
        if self._junk[ip] >= self.strikes:
            self._blocked_until[ip] = time.monotonic() + self.block_seconds
            return True
        return False

    def reset(self) -> None:
        self._junk.clear()
        self._blocked_until.clear()


def client_ip(request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def is_unwanted_turn(text: str | None) -> bool:
    """True for greetings, mash, code, and injection. Short place names are allowed."""
    ok, reason = validate_complaint_text(text)
    if ok:
        return False
    # Too-short but meaningful place replies ("bus stand") must still pass.
    if reason in {"too_short", "no_meaningful_words"}:
        t = (text or "").strip()
        return len(t) < 3
    return True


limiter = JunkLimiter()

__all__ = [
    "JunkLimiter",
    "JUNK_LIMIT_MESSAGE",
    "client_ip",
    "is_unwanted_turn",
    "limiter",
]
