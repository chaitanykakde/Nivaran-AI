"""Hard policy locks. Never decided by an LLM."""

from __future__ import annotations

LOCKED_CATEGORY_IDS: frozenset[str] = frozenset(
    {"C010", "C017", "C018", "C026", "C030"}
)
FALLBACK_DEPARTMENT_ID = "D020"
RAG_PUBLIC_STATUSES: frozenset[str] = frozenset({"RESOLVED", "CLOSED"})
ACTIVE_CLUSTER_STATUSES: frozenset[str] = frozenset(
    {"SUBMITTED", "OPEN", "IN_REVIEW", "WAITING_ON_DEPT", "PARTIALLY_RESOLVED", "REOPENED", "DISPUTED"}
)
DISPUTE_STATUSES: frozenset[str] = frozenset({"DISPUTED", "REOPENED"})


def is_policy_locked(
    *,
    category_id: str,
    sensitive: bool,
    identity_hiding: bool,
    auto_resolution_allowed: bool,
    department_id: str | None = None,
    status: str | None = None,
    context_health: str | None = None,
) -> tuple[bool, tuple[str, ...]]:
    """Return (locked, reason_codes). Unknown/missing flags fail closed."""
    reasons: list[str] = []
    if category_id in LOCKED_CATEGORY_IDS:
        reasons.append("POLICY_LOCK_SENSITIVE")
    if sensitive:
        reasons.append("POLICY_LOCK_SENSITIVE")
    if identity_hiding:
        reasons.append("POLICY_LOCK_IDENTITY_HIDING")
    if not auto_resolution_allowed:
        reasons.append("AUTO_RESOLUTION_DISALLOWED")
    if department_id == FALLBACK_DEPARTMENT_ID:
        reasons.append("D020_FALLBACK")
    if status in DISPUTE_STATUSES:
        reasons.append("DISPUTE_REOPEN")
    if context_health in {"DEGRADED_VECTOR", "DEGRADED_POLICY"}:
        reasons.append(context_health)
    # Preserve order, drop duplicates.
    uniq = tuple(dict.fromkeys(reasons))
    return bool(uniq), uniq
