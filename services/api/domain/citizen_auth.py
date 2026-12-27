"""Full citizen auth engine — JWT issuance/validation, principals, rate limiting.

Scope-separated from the officer token: signs with its OWN secret
(``CITIZEN_JWT_SECRET``) and stamps ``role=CITIZEN``. An officer token can never
validate here (different secret + role) and a citizen token can never validate in
guards/officer_auth (different secret) — the two scopes are cryptographically
isolated.

The token carries ``sv`` (session version). On password reset the account's
``token_version`` is bumped, so every previously issued token stops validating:
a stateless way to "invalidate existing sessions" with no server-side denylist
(matching the officer model). It also carries a ``cid`` alias of the subject for
interop with the lightweight receipt/login hook in guards/citizen_auth.py.

NOTE: this is the authoritative citizen-auth module for the signup/login/reset
layer (routers/citizen.py). guards/citizen_auth.py is a separate, minimal
"login OR tracking number" hook used by the resolution layer; the two coexist.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from fastapi import Header, HTTPException, Request

import catalog_path  # noqa: F401
from domain.citizen_store import CitizenAccount, get_citizen_store

CITIZEN_ROLE = "CITIZEN"


def _ttl_seconds() -> int:
    return int(os.environ.get("CITIZEN_JWT_TTL_SECONDS", str(2 * 3600)))


@dataclass(frozen=True)
class CitizenPrincipal:
    citizen_id: str
    email: str
    token_version: int


def _secret() -> bytes:
    raw = os.environ.get("CITIZEN_JWT_SECRET") or ""
    if not raw:
        raise HTTPException(status_code=503, detail="Citizen auth is not configured")
    return raw.encode("utf-8")


def issue_token(account: CitizenAccount, *, ttl_seconds: int | None = None) -> tuple[str, int]:
    """Return (token, expiry_epoch_seconds)."""
    exp = int(time.time()) + (ttl_seconds if ttl_seconds is not None else _ttl_seconds())
    payload = {
        "sub": account.citizen_id,
        "cid": account.citizen_id,  # alias for the lightweight hook's parser
        "email": account.email,
        "role": CITIZEN_ROLE,
        "sv": account.token_version,
        "exp": exp,
    }
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()
    sig = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}", exp


def _decode(token: str) -> dict:
    try:
        body, sig = token.split(".", 1)
    except ValueError as exc:
        raise HTTPException(status_code=403, detail="invalid citizen token") from exc
    expected = hmac.new(_secret(), body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise HTTPException(status_code=403, detail="invalid citizen token")
    try:
        payload = json.loads(base64.urlsafe_b64decode(body.encode()))
    except Exception as exc:
        raise HTTPException(status_code=403, detail="invalid citizen token") from exc
    if payload.get("role") != CITIZEN_ROLE:
        raise HTTPException(status_code=403, detail="not a citizen token")
    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(status_code=401, detail="citizen token expired")
    return payload


def _principal_from_payload(payload: dict) -> CitizenPrincipal:
    """Validate the token against the live account (session-version + existence)."""
    citizen_id = str(payload.get("sub") or payload.get("cid") or "")
    account = get_citizen_store().get_by_id(citizen_id)
    if account is None:
        raise HTTPException(status_code=401, detail="account no longer exists")
    if int(payload.get("sv", -1)) != account.token_version:
        raise HTTPException(status_code=401, detail="session expired, please log in again")
    return CitizenPrincipal(
        citizen_id=account.citizen_id,
        email=account.email,
        token_version=account.token_version,
    )


def _bearer(authorization: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def require_citizen(authorization: str | None = Header(default=None)) -> CitizenPrincipal:
    """FastAPI dependency: a valid citizen Bearer token, else 401/403."""
    raw = _bearer(authorization)
    if not raw:
        raise HTTPException(status_code=401, detail="citizen bearer token required")
    return _principal_from_payload(_decode(raw))


def optional_citizen(request: Request) -> CitizenPrincipal | None:
    """Best-effort: return the citizen principal if a valid token is present, else None.

    Never raises — used where login is optional (intake stamping, dual-auth
    feedback). A malformed/expired/foreign token is treated as "anonymous".
    """
    raw = _bearer(request.headers.get("authorization"))
    if not raw:
        return None
    try:
        return _principal_from_payload(_decode(raw))
    except HTTPException:
        return None
    except Exception:
        return None


# --------------------------------------------------------------------------
# Lightweight per-IP+action rate limiting for signup / login / reset.
# Fixed-window counter (single-container deployment, like guards/ratelimit.py).
# --------------------------------------------------------------------------
class CitizenRateLimiter:
    def __init__(self, limit: int | None = None, window: int = 60) -> None:
        self.limit = limit if limit is not None else int(os.environ.get("CITIZEN_AUTH_RATE_PER_MIN", "30"))
        self.window = window
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> bool:
        """Return True if allowed, False if the window limit is exceeded."""
        now = time.monotonic()
        cutoff = now - self.window
        with self._lock:
            dq = self._hits[key]
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= self.limit:
                return False
            dq.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_limiter = CitizenRateLimiter()


def enforce_rate_limit(action: str, request: Request, *, extra: str = "") -> None:
    fwd = request.headers.get("x-forwarded-for", "")
    ip = fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")
    key = f"{action}:{ip}:{extra}".lower()
    if not _limiter.check(key):
        raise HTTPException(status_code=429, detail="Too many attempts — please slow down and retry shortly.")


def reset_rate_limiter_for_tests() -> None:
    _limiter.reset()


__all__ = [
    "CITIZEN_ROLE",
    "CitizenPrincipal",
    "issue_token",
    "require_citizen",
    "optional_citizen",
    "CitizenRateLimiter",
    "enforce_rate_limit",
    "reset_rate_limiter_for_tests",
]
