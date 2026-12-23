"""Deterministic policy gate — the Part 2 hard guard.

Re-verifies ``category_master`` locks straight from the DB (never trusting the
SQS payload alone) and decides whether a grievance may ever be auto-closed.

A category is LOCKED to mandatory human review when ANY of:
  * its id is in :data:`LOCKED_AUTO_CLOSE_IDS` (C010, C017, C018, C026, C030),
  * ``sensitive`` is true,
  * ``identity_hiding`` is true,
  * ``auto_resolution_allowed`` is false,
  * the category is unknown (fail closed).

The core is a pure function over a plain policy dict so it is unit-testable with
no DB; :func:`evaluate_category` adds a DB lookup that degrades to fail-closed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Category ids that can NEVER be auto-resolved, regardless of their row flags.
LOCKED_AUTO_CLOSE_IDS: frozenset[str] = frozenset(
    {"C010", "C017", "C018", "C026", "C030"}
)


@dataclass(frozen=True)
class PolicyDecision:
    """Outcome of the policy gate for a single grievance."""

    category_id: str
    requires_human_review: bool
    auto_close_allowed: bool
    masked_relay_required: bool
    reasons: tuple[str, ...] = field(default_factory=tuple)

    def as_meta(self) -> dict:
        """Non-PII dict suitable for audit ``model_meta``."""
        return {
            "category_id": self.category_id,
            "requires_human_review": self.requires_human_review,
            "auto_close_allowed": self.auto_close_allowed,
            "masked_relay_required": self.masked_relay_required,
            "reasons": list(self.reasons),
        }


def evaluate_policy(category_id: str, policy: dict | None) -> PolicyDecision:
    """Pure core: decide from a category policy dict (or ``None`` if unknown).

    ``policy`` keys: ``sensitive``, ``identity_hiding``, ``auto_resolution_allowed``.
    """
    reasons: list[str] = []

    if category_id in LOCKED_AUTO_CLOSE_IDS:
        reasons.append("locked_category_id")

    if policy is None:
        # Unknown category -> fail closed (never silently auto-close).
        reasons.append("unknown_category")
        return PolicyDecision(
            category_id=category_id,
            requires_human_review=True,
            auto_close_allowed=False,
            masked_relay_required=True,
            reasons=tuple(reasons),
        )

    if policy.get("sensitive"):
        reasons.append("sensitive")
    if policy.get("identity_hiding"):
        reasons.append("identity_hiding")
    if not policy.get("auto_resolution_allowed", False):
        reasons.append("auto_resolution_disallowed")

    requires_human_review = bool(reasons)
    masked_relay_required = bool(policy.get("sensitive") or policy.get("identity_hiding"))

    return PolicyDecision(
        category_id=category_id,
        requires_human_review=requires_human_review,
        auto_close_allowed=not requires_human_review,
        masked_relay_required=masked_relay_required,
        reasons=tuple(reasons),
    )


def load_category_policy(conn, category_id: str) -> dict | None:
    """Fetch the authoritative policy flags for ``category_id`` from the DB.

    Returns ``None`` when the row is absent (caller fails closed). ``conn`` may
    be ``None`` (DB-gated) -> ``None``.
    """
    if conn is None:
        return None
    row = conn.execute(
        """
        SELECT sensitive, identity_hiding, auto_resolution_allowed, sla_days
        FROM category_master
        WHERE category_id = %s
        """,
        (category_id,),
    ).fetchone()
    if row is None:
        return None
    return {
        "sensitive": bool(row[0]),
        "identity_hiding": bool(row[1]),
        "auto_resolution_allowed": bool(row[2]),
        "sla_days": row[3],
    }


def evaluate_category(conn, category_id: str) -> PolicyDecision:
    """DB-backed convenience: load the policy then evaluate it (fail-closed)."""
    return evaluate_policy(category_id, load_category_policy(conn, category_id))


__all__ = [
    "LOCKED_AUTO_CLOSE_IDS",
    "PolicyDecision",
    "evaluate_policy",
    "load_category_policy",
    "evaluate_category",
]
