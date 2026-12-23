"""Officer/Admin RBAC skeleton.

Part 1 ships a minimal shared-token officer guard so triage/reopen endpoints can
exist and be tested; the full department-email JWT RBAC is Part 2. Guest flows
(stream_token / receipt_token) are unaffected.
"""

from __future__ import annotations

import os

from fastapi import Header, HTTPException

#: True when an officer token is configured for this process.
officer_rbac_enabled: bool = bool(os.environ.get("OFFICER_API_TOKEN"))


def require_officer(authorization: str | None = Header(default=None)) -> dict:
    """FastAPI dependency: authorize an officer via a bearer token (skeleton)."""
    token = os.environ.get("OFFICER_API_TOKEN")
    if not token:
        raise HTTPException(
            status_code=503,
            detail="Officer RBAC not configured (set OFFICER_API_TOKEN); full JWT RBAC is Part 2",
        )
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="officer bearer token required")
    if authorization[7:].strip() != token:
        raise HTTPException(status_code=403, detail="invalid officer token")
    return {"role": "officer"}


# Back-compat alias (older imports).
def require_officer_rbac() -> None:  # pragma: no cover
    require_officer(None)


__all__ = ["officer_rbac_enabled", "require_officer", "require_officer_rbac"]
