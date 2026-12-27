"""3-factor duplicate clustering under a root incident (``#INC``).

Related ACTIVE grievances are linked into one incident when they agree on all
THREE factors:

  1. **Semantic**  — embedding cosine similarity >= ``similarity_threshold``.
  2. **Spatial**   — same (or caller-supplied "near") taluka.
  3. **Temporal**  — submitted within ``window_hours`` of each other.

Crucially, clustering NEVER merges or deletes citizen records: every grievance
keeps its own ``#GRV`` id and status. An incident is only a shared pointer
(``duplicate_cluster_id``) linking the individual grievances.

The core (:func:`cluster_candidates`) is pure Python over plain rows + vectors,
so it is unit-testable with no DB and no AWS.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone

ACTIVE_STATUSES: frozenset[str] = frozenset({"SUBMITTED", "IN_REVIEW", "DISPUTED"})


@dataclass(frozen=True)
class GrievanceCandidate:
    """A minimal view of a grievance for clustering (no PII)."""

    grievance_id: str
    taluka: str | None
    submitted_at: datetime
    vector: list[float]
    status: str = "SUBMITTED"


@dataclass
class Incident:
    """A root incident grouping related grievances. Members keep their own ids."""

    incident_id: str
    grievance_ids: list[str] = field(default_factory=list)

    def add(self, grievance_id: str) -> None:
        if grievance_id not in self.grievance_ids:
            self.grievance_ids.append(grievance_id)

    @property
    def is_shared(self) -> bool:
        return len(self.grievance_ids) > 1


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Cosine similarity; robust to non-normalized inputs and zero vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (math.sqrt(na) * math.sqrt(nb))


def make_incident_id(seq: int, *, year: int | None = None) -> str:
    """Generate an ``INC-YYYY-NNNNNN`` identifier (deterministic given seq/year)."""
    year = year or datetime.now(timezone.utc).year
    return f"INC-{year:04d}-{seq:06d}"


def _taluka_match(a: str | None, b: str | None, near: dict[str, set[str]] | None) -> bool:
    if a is None or b is None:
        return False
    if a == b:
        return True
    if near:
        return b in near.get(a, set()) or a in near.get(b, set())
    return False


def _within_window(a: datetime, b: datetime, window_hours: int) -> bool:
    delta = abs((a - b).total_seconds())
    return delta <= window_hours * 3600.0


def cluster_candidates(
    candidates: list[GrievanceCandidate],
    *,
    similarity_threshold: float = 0.86,
    window_hours: int = 72,
    near_talukas: dict[str, set[str]] | None = None,
    incident_start_seq: int = 1,
    year: int | None = None,
) -> dict[str, Incident]:
    """Link active candidates into incidents using the 3-factor rule.

    Returns a mapping ``grievance_id -> Incident``. Every active grievance is
    assigned to exactly one incident (a singleton if it matches nothing), and
    each grievance id is preserved. Inactive grievances are skipped entirely.

    Deterministic: candidates are processed in a stable order (submitted_at,
    then grievance_id), so incident numbering is reproducible.
    """
    active = [c for c in candidates if c.status in ACTIVE_STATUSES]
    active.sort(key=lambda c: (c.submitted_at, c.grievance_id))

    assignment: dict[str, Incident] = {}
    incidents: list[Incident] = []
    seq = incident_start_seq

    for cand in active:
        placed: Incident | None = None
        for incident in incidents:
            # Compare against the incident's first (anchor) member for stability.
            anchor_id = incident.grievance_ids[0]
            anchor = next(c for c in active if c.grievance_id == anchor_id)
            if (
                cosine_similarity(cand.vector, anchor.vector) >= similarity_threshold
                and _taluka_match(cand.taluka, anchor.taluka, near_talukas)
                and _within_window(cand.submitted_at, anchor.submitted_at, window_hours)
            ):
                placed = incident
                break

        if placed is None:
            placed = Incident(incident_id=make_incident_id(seq, year=year))
            incidents.append(placed)
            seq += 1

        placed.add(cand.grievance_id)
        assignment[cand.grievance_id] = placed

    return assignment


__all__ = [
    "ACTIVE_STATUSES",
    "GrievanceCandidate",
    "Incident",
    "cosine_similarity",
    "make_incident_id",
    "cluster_candidates",
]
