"""Deferred Officer/Admin RBAC hook (Part 2).

Part 1 parks admin/officer routes cleanly. The hook exists so routes can be added
later without restructuring; invoking it now returns 501 Not Implemented.
"""

from __future__ import annotations

from fastapi import HTTPException

#: Nullable feature flag; flipped on in Part 2 when department-email JWT lands.
officer_rbac_enabled: bool = False


def require_officer_rbac() -> None:  # pragma: no cover - parked for Part 2
    raise HTTPException(status_code=501, detail="Officer/Admin RBAC is deferred to Part 2")


__all__ = ["officer_rbac_enabled", "require_officer_rbac"]
