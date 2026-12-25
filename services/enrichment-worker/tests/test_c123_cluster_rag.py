"""Active-first clustering, unmapped isolation, honest RAG floor."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for extra in (
    ROOT / "packages" / "db",
    ROOT / "packages" / "catalog",
    ROOT / "services" / "routing-worker",
    ROOT / "services" / "enrichment-worker",
):
    sys.path.insert(0, str(extra))

from incident_cluster import IncidentCandidate, decide_cluster
from routing_policy import evaluate
from nivaran_catalog.provider import CatalogProvider
from tiered_rag import LEXICAL_OK_FLOOR, VECTOR_OK_FLOOR, Precedent, _health_for, _passes_floor


def _unit_at_cosine(score: float) -> list[float]:
    import math

    return [score, math.sqrt(max(0.0, 1.0 - score * score))]


def test_unmapped_taluka_never_clusters_into_public_incident():
    now = datetime.now(timezone.utc)
    decision = decide_cluster(
        taluka_id=None,
        category_id="C003",
        vector=[1.0, 0.0],
        occurred_at=now,
        active=[
            IncidentCandidate(
                incident_id="i1",
                incident_code="INC-2026-000001",
                taluka_id="T015",
                category_id="C003",
                status="OPEN",
                centroid=[1.0, 0.0],
                created_at=now,
            )
        ],
        recently_resolved=[],
        sensitive=False,
        identity_hiding=False,
    )
    assert decision.reason_code == "UNMAPPED_LOCATION"
    assert decision.action == "CREATE_NEW"


def test_active_near_miss_with_locality_attaches_and_blocks_spike():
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
            locality="Shivaji Chowk",
            complaint_text="water leak near Shivaji Chowk",
        )
    ]
    resolved = [
        IncidentCandidate(
            incident_id="i2",
            incident_code="INC-2026-000002",
            taluka_id="T015",
            category_id="C003",
            status="RESOLVED",
            centroid=_unit_at_cosine(0.95),
            created_at=now,
            resolved_at=now,
        )
    ]
    decision = decide_cluster(
        taluka_id="T015",
        category_id="C003",
        vector=_unit_at_cosine(0.80),
        occurred_at=now,
        active=active,
        recently_resolved=resolved,
        sensitive=False,
        identity_hiding=False,
        locality="Shivaji Chowk",
        complaint_text="pipeline leak at Shivaji Chowk",
    )
    assert decision.action == "ATTACH_ACTIVE"
    assert decision.reason_code == "ATTACHED_NEAR_MISS"


def test_weak_lexical_hits_are_not_ok():
    weak = Precedent(grievance_id="GRV-1", similarity=0.22, tier="tier3")
    assert _passes_floor(weak) is False
    assert _health_for([weak], vector_used=False) == "NOVEL_CASE"
    strong = Precedent(grievance_id="GRV-2", similarity=0.80, tier="tier1")
    assert strong.similarity >= VECTOR_OK_FLOOR
    assert LEXICAL_OK_FLOOR == 0.45
    assert _health_for([strong], vector_used=True) == "OK"


def test_compound_and_unmapped_policy_locks():
    catalog = CatalogProvider()
    compound = evaluate(catalog, category_id="C003", department_id="D002", is_compound=True)
    assert compound.lane == "HUMAN_QUEUE"
    assert compound.reason_code == "MULTI_DEPT_COORDINATION"
    assert compound.department_id == "D020"
    unmapped = evaluate(catalog, category_id="C003", department_id="D002", unmapped_location=True)
    assert unmapped.lane == "HUMAN_QUEUE"
    assert unmapped.reason_code == "UNMAPPED_LOCATION_TRIAGE"
    fallback = evaluate(catalog, category_id="C003", department_id="D002", llm_unavailable=True)
    assert fallback.lane == "HUMAN_QUEUE"
    assert fallback.reason_code == "LLM_UNAVAILABLE"
