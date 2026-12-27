"""Citizen-auth guard surface.

This is the public import surface every router uses for citizen identity. The
authoritative engine (JWT issuance/validation, principals, per-IP rate limiting)
lives in ``domain/citizen_auth.py``; this module re-exports it so routers and
tests can ``from guards.citizen_auth import ...`` without reaching into
``domain``. It also adds the minimal "login OR tracking number" hook that the
resolution-layer confirmation path uses.

Access model (see docs/CITIZEN_NOTIFICATION_AND_ACCESS.md):
  * ANONYMOUS citizen — tracks / confirms via the tracking number
    (grievance_id + one-time receipt_token). The receipt-token guard is NOT
    weakened: without a valid citizen token, a valid receipt_token is required.
  * REGISTERED citizen — a valid citizen JWT whose citizen_id owns the grievance
    authorises without the receipt_token.
"""

from __future__ import annotations

# Re-export the authoritative engine so this remains the single import surface.
from domain.citizen_auth import (  # noqa: F401
    CITIZEN_ROLE,
    CitizenPrincipal,
    CitizenRateLimiter,
    enforce_rate_limit,
    issue_token,
    optional_citizen,
    require_citizen,
    reset_rate_limiter_for_tests,
)


def resolve_citizen_access(
    *,
    grievance_id: str,
    principal: "CitizenPrincipal | None",
    receipt_token: str | None,
    receipt_verifier,
    owns_grievance=None,
) -> str:
    """Authorise a confirm/dispute action by LOGIN or the TRACKING NUMBER.

    ``principal`` is the result of :func:`optional_citizen` (or ``None``).
    Returns ``"login"`` or ``"receipt"`` on success; raises ``PermissionError``
    when neither a valid owning citizen session nor a valid receipt_token holds.
    Used by the resolution layer; the public /feedback route performs the same
    dual check inline.
    """
    if principal is not None:
        cid = getattr(principal, "citizen_id", None)
        if cid and (owns_grievance is None or owns_grievance(cid, grievance_id)):
            return "login"
    if receipt_token and receipt_verifier(grievance_id, receipt_token):
        return "receipt"
    raise PermissionError("valid receipt_token or citizen login required")


__all__ = [
    "CITIZEN_ROLE",
    "CitizenPrincipal",
    "CitizenRateLimiter",
    "enforce_rate_limit",
    "issue_token",
    "optional_citizen",
    "require_citizen",
    "reset_rate_limiter_for_tests",
    "resolve_citizen_access",
]
