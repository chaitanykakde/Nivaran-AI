"""Offline unit tests for Component 2/3 pure functions."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
# Insert enrichment-worker last so it wins over services/workers/clustering.py.
for extra in (
    ROOT / "packages" / "db",
    ROOT / "packages" / "catalog",
    ROOT / "services" / "routing-worker",
    ROOT / "services" / "enrichment-worker",
):
    sys.path.insert(0, str(extra))

from incident_cluster import IncidentCandidate, cosine_similarity, decide_cluster
from drafter import draft_once
from nivaran_catalog.locks import is_policy_locked
from nivaran_catalog.provider import CatalogProvider
from nivaran_db.locks import advisory_lock_key
from routing_policy import evaluate


def _vec(seed: float) -> list[float]:
    v = [0.0] * 8
    v[0] = seed
    v[1] = 1.0 - seed
    return v


def test_locked_categories_and_d020_and_dispute():
    locked, reasons = is_policy_locked(
        category_id="C010",
        sensitive=True,
        identity_hiding=True,
        auto_resolution_allowed=False,
        department_id="D001",
    )
    assert locked and "POLICY_LOCK_SENSITIVE" in reasons
    locked, reasons = is_policy_locked(
        category_id="C001",
        sensitive=False,
        identity_hiding=False,
        auto_resolution_allowed=True,
        department_id="D020",
    )
    assert "D020_FALLBACK" in reasons
    locked, reasons = is_policy_locked(
        category_id="C001",
        sensitive=False,
        identity_hiding=False,
        auto_resolution_allowed=True,
        status="DISPUTED",
    )
    assert "DISPUTE_REOPEN" in reasons


def test_catalog_provider_closed_sets():
    catalog = CatalogProvider(ttl_seconds=60)
    assert catalog.category("C001") is not None
    assert catalog.category("C030").locked is True
    assert len(catalog.list_categories()) == 30
    assert len(catalog.list_departments()) == 20
    assert len(catalog.list_taluka_names()) == 16
    assert catalog.resolve_department("D999") == "D020"


def test_sensitive_never_joins_public_incident():
    now = datetime.now(timezone.utc)
    active = [
        IncidentCandidate(
            incident_id="i1",
            incident_code="INC-2026-000001",
            taluka_id="T015",
            category_id="C003",
            status="OPEN",
            centroid=_vec(0.9),
            created_at=now,
        )
    ]
    decision = decide_cluster(
        taluka_id="T015",
        category_id="C003",
        vector=_vec(0.9),
        occurred_at=now,
        active=active,
        recently_resolved=[],
        sensitive=True,
        identity_hiding=True,
    )
    assert decision.action == "CREATE_NEW"
    assert decision.reason_code == "PRIVATE_ISOLATED"


def test_attach_active_and_post_closure_spike():
    now = datetime.now(timezone.utc)
    active = [
        IncidentCandidate(
            incident_id="i1",
            incident_code="INC-2026-000001",
            taluka_id="T015",
            category_id="C003",
            status="OPEN",
            centroid=_vec(0.95),
            created_at=now,
        )
    ]
    attached = decide_cluster(
        taluka_id="T015",
        category_id="C003",
        vector=_vec(0.95),
        occurred_at=now,
        active=active,
        recently_resolved=[],
        sensitive=False,
        identity_hiding=False,
        similarity_threshold=0.5,
    )
    assert attached.action == "ATTACH_ACTIVE"

    resolved = [
        IncidentCandidate(
            incident_id="i2",
            incident_code="INC-2026-000002",
            taluka_id="T015",
            category_id="C003",
            status="RESOLVED",
            centroid=_vec(0.95),
            created_at=now - timedelta(days=3),
            resolved_at=now - timedelta(hours=2),
        )
    ]
    spike = decide_cluster(
        taluka_id="T015",
        category_id="C003",
        vector=_vec(0.95),
        occurred_at=now,
        active=[],
        recently_resolved=resolved,
        sensitive=False,
        identity_hiding=False,
        similarity_threshold=0.5,
    )
    assert spike.action == "POST_CLOSURE_SPIKE"
    assert spike.link_type == "POST_CLOSURE_SPIKE"


def test_advisory_lock_key_is_stable():
    assert advisory_lock_key("T015", "C003") == advisory_lock_key("T015", "C003")
    assert advisory_lock_key("T015", "C003") != advisory_lock_key("T015", "C004")


def test_policy_gate_human_queue_on_degraded():
    catalog = CatalogProvider()
    decision = evaluate(
        catalog,
        category_id="C001",
        department_id="D001",
        context_health="DEGRADED_VECTOR",
    )
    assert decision.lane == "HUMAN_QUEUE"


def test_drafter_one_way_escalation():
    low = draft_once(complaint_text="short", precedent_count=0, auto_resolution_allowed=True)
    assert low.lane == "HUMAN_QUEUE"
    proof = draft_once(
        complaint_text="please inspect the site and attach photo proof of repair",
        precedent_count=2,
        auto_resolution_allowed=True,
    )
    assert proof.reason_code == "PROOF_REQUIRED"
    ok = draft_once(
        complaint_text="water pipeline leak near the main road for three days",
        precedent_count=2,
        auto_resolution_allowed=True,
    )
    assert ok.lane == "AI_LANE"


def test_cosine_identical():
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == 1.0


def _unit_at_cosine(score: float) -> list[float]:
    """Return a 2-D unit vector whose cosine with [1, 0] is ``score``."""
    import math

    return [score, math.sqrt(max(0.0, 1.0 - score * score))]


def test_default_attach_threshold_is_081():
    now = datetime.now(timezone.utc)
    active = [
        IncidentCandidate(
            incident_id="i1",
            incident_code="INC-2026-000001",
            taluka_id="T015",
            category_id="C003",
            status="OPEN",
            centroid=[1.0, 0.0],
            created_at=now,
        )
    ]
    near_miss = decide_cluster(
        taluka_id="T015",
        category_id="C003",
        vector=_unit_at_cosine(0.7934),
        occurred_at=now,
        active=active,
        recently_resolved=[],
        sensitive=False,
        identity_hiding=False,
    )
    # cosine 0.7934 is inside the 0.78 near-miss band; without locality overlap
    # the hard rule still blocks POST_CLOSURE_SPIKE and records CANDIDATE_RELATED.
    assert near_miss.action == "CREATE_NEW"
    assert near_miss.reason_code == "CANDIDATE_RELATED"
    assert near_miss.best_active_cosine >= 0.78

    attached = decide_cluster(
        taluka_id="T015",
        category_id="C003",
        vector=_unit_at_cosine(0.81),
        occurred_at=now,
        active=active,
        recently_resolved=[],
        sensitive=False,
        identity_hiding=False,
    )
    assert attached.action == "ATTACH_ACTIVE"
    assert attached.score >= 0.81


def test_reopened_status_is_dispute_locked():
    locked, reasons = is_policy_locked(
        category_id="C001",
        sensitive=False,
        identity_hiding=False,
        auto_resolution_allowed=True,
        status="REOPENED",
    )
    assert locked and "DISPUTE_REOPEN" in reasons
