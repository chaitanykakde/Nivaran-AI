"""Resolution playbook as DATA (never model-invented).

Maps every catalog category C001..C030 to the field action the correct
department must take, the SLA window, and the closure rule. This is the
authoritative source for "what does *solved* mean for this category" and is a
pure, offline-safe table. ``department_id`` and ``default_sla_days`` default to
the values baked in here (generated from the Part 1 category master), but a
live :class:`CatalogProvider` — when passed — wins so the playbook never drifts
from the catalog.

Action types
------------
- ``inspection``   : send a team to assess / verify the condition on site.
- ``repair``       : physical fix / service delivery (fill pothole, fix leak,
                     clear drain, restore collection).
- ``verification`` : verify a record / document / scheme / service delivery.
- ``referral``     : hand to a specialised or protected authority. Used for the
                     five locked sensitive categories (never AI-closed).
- ``review``       : internal coordination / escalation review (mis-route,
                     repeated unresolved, multi-department compound).

Close rules
-----------
- ``citizen_confirmation`` : AI may close once the department task is DONE *and*
                             the citizen confirms (or the ack window lapses by
                             policy upstream).
- ``human_only``           : only a human officer may close (the five locked
                             sensitive categories, and any sensitive /
                             identity-hiding grievance regardless of category).

The five locked categories (C010, C017, C018, C026, C030) are ``ai_closeable =
False`` and ``close_rule = human_only``: the AI may FILE the department task but
only a human closes the ticket.
"""

from __future__ import annotations

from dataclasses import dataclass

# Action-type vocabulary (closed set).
ACTION_INSPECTION = "inspection"
ACTION_REPAIR = "repair"
ACTION_VERIFICATION = "verification"
ACTION_REFERRAL = "referral"
ACTION_REVIEW = "review"
ACTION_TYPES: frozenset[str] = frozenset(
    {ACTION_INSPECTION, ACTION_REPAIR, ACTION_VERIFICATION, ACTION_REFERRAL, ACTION_REVIEW}
)

# Close-rule vocabulary (closed set).
CLOSE_CITIZEN_CONFIRMATION = "citizen_confirmation"
CLOSE_HUMAN_ONLY = "human_only"

# The five hard-locked sensitive categories. Mirrors nivaran_catalog.locks so the
# resolution layer is self-contained even when the catalog is not on the path.
LOCKED_CATEGORY_IDS: frozenset[str] = frozenset({"C010", "C017", "C018", "C026", "C030"})

FALLBACK_DEPARTMENT_ID = "D020"


@dataclass(frozen=True)
class PlaybookEntry:
    """One category's resolution recipe."""

    category_id: str
    action_type: str
    department_id: str
    default_sla_days: int
    close_rule: str
    ai_closeable: bool

    def as_dict(self) -> dict:
        return {
            "category_id": self.category_id,
            "action_type": self.action_type,
            "department_id": self.department_id,
            "default_sla_days": self.default_sla_days,
            "close_rule": self.close_rule,
            "ai_closeable": self.ai_closeable,
        }


# (category_id, action_type, department_id, default_sla_days) — department_id and
# default_sla_days mirror packages/seed-data/fixtures/grievance_category_master.csv.
# close_rule / ai_closeable are derived from the locked set.
_RAW: tuple[tuple[str, str, str, int], ...] = (
    ("C001", ACTION_REPAIR, "D001", 5),
    ("C002", ACTION_REPAIR, "D001", 7),
    ("C003", ACTION_REPAIR, "D002", 3),
    ("C004", ACTION_INSPECTION, "D002", 5),
    ("C005", ACTION_INSPECTION, "D002", 2),
    ("C006", ACTION_REPAIR, "D003", 2),
    ("C007", ACTION_REPAIR, "D003", 4),
    ("C008", ACTION_REPAIR, "D003", 2),
    ("C009", ACTION_REPAIR, "D005", 5),
    ("C010", ACTION_REFERRAL, "D005", 1),   # LOCKED — electrical hazard
    ("C011", ACTION_INSPECTION, "D004", 5),
    ("C012", ACTION_INSPECTION, "D004", 2),
    ("C013", ACTION_VERIFICATION, "D006", 10),
    ("C014", ACTION_VERIFICATION, "D006", 15),
    ("C015", ACTION_INSPECTION, "D007", 7),
    ("C016", ACTION_INSPECTION, "D008", 7),
    ("C017", ACTION_REFERRAL, "D017", 1),   # LOCKED — women safety
    ("C018", ACTION_REFERRAL, "D018", 1),   # LOCKED — child protection
    ("C019", ACTION_VERIFICATION, "D010", 10),
    ("C020", ACTION_INSPECTION, "D011", 7),
    ("C021", ACTION_INSPECTION, "D012", 5),
    ("C022", ACTION_VERIFICATION, "D013", 7),
    ("C023", ACTION_REPAIR, "D013", 5),
    ("C024", ACTION_VERIFICATION, "D014", 3),
    ("C025", ACTION_VERIFICATION, "D015", 7),
    ("C026", ACTION_REFERRAL, "D016", 1),   # LOCKED — public safety threat
    ("C027", ACTION_INSPECTION, "D019", 1),
    ("C028", ACTION_REVIEW, "D020", 3),
    ("C029", ACTION_REVIEW, "D020", 5),
    ("C030", ACTION_REFERRAL, "D004", 3),   # LOCKED — confidential medical
)


def _build() -> dict[str, PlaybookEntry]:
    out: dict[str, PlaybookEntry] = {}
    for category_id, action_type, department_id, sla_days in _RAW:
        locked = category_id in LOCKED_CATEGORY_IDS
        out[category_id] = PlaybookEntry(
            category_id=category_id,
            action_type=action_type,
            department_id=department_id,
            default_sla_days=sla_days,
            close_rule=CLOSE_HUMAN_ONLY if locked else CLOSE_CITIZEN_CONFIRMATION,
            ai_closeable=not locked,
        )
    return out


PLAYBOOK: dict[str, PlaybookEntry] = _build()


def get_resolution_playbook(category_id: str | None, *, catalog=None) -> PlaybookEntry | None:
    """Tool: resolve a category to its resolution recipe.

    Returns ``None`` for an unknown category (caller must route to the human
    queue — fail closed). When a :class:`CatalogProvider` is supplied, its
    ``department_id`` / ``sla_days`` and its sensitivity flags win over the baked
    defaults so the playbook can never contradict the live catalog; a category
    the catalog marks sensitive / identity-hiding / non-auto-resolvable is forced
    to ``human_only`` even if it is not in the hard-locked five.
    """
    if not category_id:
        return None
    entry = PLAYBOOK.get(category_id)
    if entry is None:
        return None
    if catalog is None:
        return entry
    policy = catalog.category(category_id)
    if policy is None:
        return entry
    locked = (
        category_id in LOCKED_CATEGORY_IDS
        or bool(getattr(policy, "sensitive", False))
        or bool(getattr(policy, "identity_hiding", False))
        or not bool(getattr(policy, "auto_resolution_allowed", True))
    )
    return PlaybookEntry(
        category_id=category_id,
        action_type=entry.action_type,
        department_id=getattr(policy, "department_id", entry.department_id) or entry.department_id,
        default_sla_days=int(getattr(policy, "sla_days", entry.default_sla_days) or entry.default_sla_days),
        close_rule=CLOSE_HUMAN_ONLY if locked else CLOSE_CITIZEN_CONFIRMATION,
        ai_closeable=not locked,
    )


def is_ai_closeable(category_id: str | None) -> bool:
    entry = PLAYBOOK.get(category_id or "")
    return bool(entry and entry.ai_closeable)


__all__ = [
    "PlaybookEntry",
    "PLAYBOOK",
    "get_resolution_playbook",
    "is_ai_closeable",
    "LOCKED_CATEGORY_IDS",
    "ACTION_TYPES",
    "ACTION_INSPECTION",
    "ACTION_REPAIR",
    "ACTION_VERIFICATION",
    "ACTION_REFERRAL",
    "ACTION_REVIEW",
    "CLOSE_CITIZEN_CONFIRMATION",
    "CLOSE_HUMAN_ONLY",
    "FALLBACK_DEPARTMENT_ID",
]
