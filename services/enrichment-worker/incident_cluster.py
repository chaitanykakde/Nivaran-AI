"""Pure 3-factor #INC matching. No DB, no LLM."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone

ACTIVE_INCIDENT_STATUSES: frozenset[str] = frozenset(
    {"OPEN", "IN_REVIEW", "PARTIALLY_RESOLVED", "REOPENED"}
)


@dataclass(frozen=True)
class IncidentCandidate:
    incident_id: str
    incident_code: str
    taluka_id: str
    category_id: str
    status: str
    centroid: list[float]
    created_at: datetime
    resolved_at: datetime | None = None
    is_private_isolated: bool = False


@dataclass(frozen=True)
class ClusterDecision:
    action: str  # ATTACH_ACTIVE | CREATE_NEW | POST_CLOSURE_SPIKE | NEAR_CLOSE_OVERLAP
    incident_id: str | None
    incident_code: str | None
    link_type: str | None
    score: float
    reason_code: str


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = na = nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (math.sqrt(na) * math.sqrt(nb))


def make_incident_code(seq: int, *, year: int | None = None) -> str:
    year = year or datetime.now(timezone.utc).year
    return f"INC-{year:04d}-{seq:06d}"


def _within_window(a: datetime, b: datetime, window_hours: int) -> bool:
    return abs((a - b).total_seconds()) <= window_hours * 3600.0


def decide_cluster(
    *,
    taluka_id: str,
    category_id: str,
    vector: list[float],
    occurred_at: datetime,
    active: list[IncidentCandidate],
    recently_resolved: list[IncidentCandidate],
    sensitive: bool,
    identity_hiding: bool,
    similarity_threshold: float = 0.86,
    window_hours: int = 72,
    grace_hours: int = 48,
) -> ClusterDecision:
    """Deterministic match. Sensitive cases never join a public incident."""
    if sensitive or identity_hiding:
        return ClusterDecision(
            action="CREATE_NEW",
            incident_id=None,
            incident_code=None,
            link_type=None,
            score=0.0,
            reason_code="PRIVATE_ISOLATED",
        )

    best: IncidentCandidate | None = None
    best_score = 0.0
    for cand in active:
        if cand.is_private_isolated:
            continue
        if cand.taluka_id != taluka_id or cand.category_id != category_id:
            continue
        if cand.status not in ACTIVE_INCIDENT_STATUSES:
            continue
        if not _within_window(occurred_at, cand.created_at, window_hours):
            continue
        score = cosine_similarity(vector, cand.centroid)
        if score >= similarity_threshold and score > best_score:
            best = cand
            best_score = score
    if best is not None:
        return ClusterDecision(
            action="ATTACH_ACTIVE",
            incident_id=best.incident_id,
            incident_code=best.incident_code,
            link_type=None,
            score=best_score,
            reason_code="ATTACHED_ACTIVE",
        )

    grace_best: IncidentCandidate | None = None
    grace_score = 0.0
    for cand in recently_resolved:
        if cand.taluka_id != taluka_id or cand.category_id != category_id:
            continue
        if cand.resolved_at is None:
            continue
        if not _within_window(occurred_at, cand.resolved_at, grace_hours):
            continue
        score = cosine_similarity(vector, cand.centroid)
        if score >= similarity_threshold and score > grace_score:
            grace_best = cand
            grace_score = score
    if grace_best is not None:
        return ClusterDecision(
            action="POST_CLOSURE_SPIKE",
            incident_id=grace_best.incident_id,
            incident_code=grace_best.incident_code,
            link_type="POST_CLOSURE_SPIKE",
            score=grace_score,
            reason_code="POST_CLOSURE_SPIKE",
        )

    return ClusterDecision(
        action="CREATE_NEW",
        incident_id=None,
        incident_code=None,
        link_type=None,
        score=0.0,
        reason_code="CREATED_NEW",
    )


def update_centroid(old: list[float], new: list[float], member_count: int) -> list[float]:
    if not old:
        return list(new)
    n = max(member_count, 1)
    mixed = [(o * n + v) / (n + 1) for o, v in zip(old, new)]
    norm = math.sqrt(sum(x * x for x in mixed)) or 1.0
    return [x / norm for x in mixed]
