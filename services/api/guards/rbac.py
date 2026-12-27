"""Deprecated RBAC shim. Canonical officer auth lives in guards.officer_auth."""

from __future__ import annotations

import os

from guards.officer_auth import require_officer

officer_rbac_enabled: bool = bool(os.environ.get("OFFICER_API_TOKEN") or os.environ.get("OFFICER_JWT_SECRET"))


def require_officer_rbac() -> None:  # pragma: no cover
    require_officer(None)


__all__ = ["officer_rbac_enabled", "require_officer", "require_officer_rbac"]
