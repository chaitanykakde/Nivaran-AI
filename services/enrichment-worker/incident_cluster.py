"""Pure 3-factor #INC matching. No DB, no LLM."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone

ACTIVE_INCIDENT_STATUSES: frozenset[str] = frozenset(
    {"OPEN", "IN_REVIEW", "PARTIALLY_RESOLVED", "REOPENED"}
)
NEAR_MISS_FLOOR = 0.78
ATTACH_THRESHOLD = 0.81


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
    locality: str | None = None
    complaint_text: str | None = None


@dataclass(frozen=True)
class ClusterDecision:
    action: str  # ATTACH_ACTIVE | CREATE_NEW | POST_CLOSURE_SPIKE | NEAR_CLOSE_OVERLAP | UNMAPPED
    incident_id: str | None
    incident_code: str | None
    link_type: str | None
    score: float
    reason_code: str
    best_active_cosine: float = 0.0
    threshold_used: float = ATTACH_THRESHOLD
    candidate_incident_id: str | None = None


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


def _normalize_place(value: str | None) -> str:
    return re.sub(r"[^a-z0-9\u0900-\u097f]+", " ", (value or "").lower()).strip()


def locality_overlap(left: str | None, right: str | None) -> bool:
    a, b = _normalize_place(left), _normalize_place(right)
    if not a or not b:
        return False
    return a == b or a in b or b in a


def lexical_overlap(left: str | None, right: str | None) -> bool:
    a = set(_normalize_place(left).split())
    b = set(_normalize_place(right).split())
    if not a or not b:
        return False
    return len(a & b) / max(len(a | b), 1) >= 0.35


def decide_cluster(
    *,
    taluka_id: str | None,
    category_id: str,
    vector: list[float],
    occurred_at: datetime,
    active: list[IncidentCandidate],
    recently_resolved: list[IncidentCandidate],
    sensitive: bool,
    identity_hiding: bool,
    similarity_threshold: float = ATTACH_THRESHOLD,
    window_hours: int = 72,
    grace_hours: int = 48,
    locality: str | None = None,
    complaint_text: str | None = None,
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
            threshold_used=similarity_threshold,
        )

    if not taluka_id or taluka_id == "UNMAPPED":
        return ClusterDecision(
            action="CREATE_NEW",
            incident_id=None,
            incident_code=None,
            link_type=None,
            score=0.0,
            reason_code="UNMAPPED_LOCATION",
            threshold_used=similarity_threshold,
        )

    best: IncidentCandidate | None = None
    best_score = 0.0
    near: IncidentCandidate | None = None
    near_score = 0.0
    eligible_active: IncidentCandidate | None = None
    eligible_score = 0.0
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
        if score > best_score:
            best = cand
            best_score = score
        if score >= similarity_threshold and score > eligible_score:
            eligible_active = cand
            eligible_score = score
        overlap = locality_overlap(locality, cand.locality) or lexical_overlap(
            complaint_text, cand.complaint_text
        )
        if NEAR_MISS_FLOOR <= score < similarity_threshold and overlap and score > near_score:
            near = cand
            near_score = score

    if eligible_active is not None:
        return ClusterDecision(
            action="ATTACH_ACTIVE",
            incident_id=eligible_active.incident_id,
            incident_code=eligible_active.incident_code,
            link_type=None,
            score=eligible_score,
            reason_code="ATTACHED_ACTIVE",
            best_active_cosine=best_score,
            threshold_used=similarity_threshold,
            candidate_incident_id=eligible_active.incident_id,
        )
    if near is not None:
        return ClusterDecision(
            action="ATTACH_ACTIVE",
            incident_id=near.incident_id,
            incident_code=near.incident_code,
            link_type="CANDIDATE_RELATED",
            score=near_score,
            reason_code="ATTACHED_NEAR_MISS",
            best_active_cosine=best_score,
            threshold_used=NEAR_MISS_FLOOR,
            candidate_incident_id=near.incident_id,
        )
    # Hard rule: an eligible OPEN incident at cosine >= 0.78 blocks POST_CLOSURE_SPIKE.
    if best is not None and best_score >= NEAR_MISS_FLOOR:
        return ClusterDecision(
            action="CREATE_NEW",
            incident_id=None,
            incident_code=None,
            link_type="CANDIDATE_RELATED",
            score=best_score,
            reason_code="CANDIDATE_RELATED",
            best_active_cosine=best_score,
            threshold_used=NEAR_MISS_FLOOR,
            candidate_incident_id=best.incident_id,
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
            best_active_cosine=best_score,
            threshold_used=similarity_threshold,
            candidate_incident_id=grace_best.incident_id,
        )

    return ClusterDecision(
        action="CREATE_NEW",
        incident_id=None,
        incident_code=None,
        link_type=None,
        score=0.0,
        reason_code="CREATED_NEW",
        best_active_cosine=best_score,
        threshold_used=similarity_threshold,
        candidate_incident_id=best.incident_id if best is not None else None,
    )


def update_centroid(old: list[float], new: list[float], member_count: int) -> list[float]:
    if not old:
        return list(new)
    n = max(member_count, 1)
    mixed = [(o * n + v) / (n + 1) for o, v in zip(old, new)]
    norm = math.sqrt(sum(x * x for x in mixed)) or 1.0
    return [x / norm for x in mixed]
