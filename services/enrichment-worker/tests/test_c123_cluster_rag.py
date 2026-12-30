"""Active-first clustering, unmapped isolation, honest RAG floor."""

from __future__ import annotations

import sys

import pytest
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

from incident_cluster import IncidentCandidate, decide_cluster, places_conflict
from routing_policy import evaluate
from nivaran_catalog.provider import CatalogProvider
from tiered_rag import LEXICAL_OK_FLOOR, VECTOR_OK_FLOOR, Precedent, _dedupe_precedents, _health_for, _passes_floor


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


def test_conflicting_landmarks_never_merge_same_taluka():
    now = datetime.now(timezone.utc)
    active = [
        IncidentCandidate(
            incident_id="i1",
            incident_code="INC-2026-000010",
            taluka_id="T015",
            category_id="C009",
            status="OPEN",
            centroid=[1.0, 0.0],
            created_at=now,
            locality="Shivaji Chowk, Nanded",
            complaint_text="Streetlight not working near Shivaji Chowk Nanded",
        )
    ]
    assert places_conflict("Nanded bus stand, Nanded", "Shivaji Chowk, Nanded") is True
    assert places_conflict("Nanded bus stand, Nanded", "central bustand") is False
    decision = decide_cluster(
        taluka_id="T015",
        category_id="C009",
        vector=_unit_at_cosine(0.94),
        occurred_at=now,
        active=active,
        recently_resolved=[],
        sensitive=False,
        identity_hiding=False,
        locality="Nanded bus stand, Nanded",
        complaint_text="Streetlight not working near Nanded bus stand",
    )
    assert decision.action == "CREATE_NEW"
    assert decision.reason_code == "CANDIDATE_RELATED"


def test_unlocalized_candidate_requires_high_similarity_when_place_not_mentioned():
    now = datetime.now(timezone.utc)
    active = [
        IncidentCandidate(
            incident_id="i1",
            incident_code="INC-2026-000038",
            taluka_id="T006",
            category_id="C003",
            status="OPEN",
            centroid=[1.0, 0.0],
            created_at=now,
            locality=None,
            complaint_text="Overhead water tank overflow flooding Hadgaon town lane since dawn",
        )
    ]
    decision = decide_cluster(
        taluka_id="T006",
        category_id="C003",
        vector=_unit_at_cosine(0.82),
        occurred_at=now,
        active=active,
        recently_resolved=[],
        sensitive=False,
        identity_hiding=False,
        locality="Hadgaon bus stand, Hadgaon",
        complaint_text="Drinking water pipeline burst near Hadgaon bus stand",
    )
    assert decision.action == "CREATE_NEW"


def test_rag_dedupe_prefers_distinct_precedents():
    items = [
        Precedent("GRV-1", 0.90, "tier1", "same text|same res"),
        Precedent("GRV-2", 0.90, "tier1", "same text|same res"),
        Precedent("GRV-3", 0.85, "tier1", "other text|other res"),
    ]
    picked = _dedupe_precedents(items, k=2)
    assert [p.grievance_id for p in picked] == ["GRV-1", "GRV-3"]


def test_routing_sibling_does_not_inherit_dispute_reopen():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "routing_worker_mod",
        ROOT / "services" / "routing-worker" / "worker.py",
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    assert "DISPUTE_REOPEN" in mod._NON_INHERITABLE_REASONS
    assert "PROOF_REQUIRED" in mod._NON_INHERITABLE_REASONS


@pytest.mark.parametrize(("old_place", "cosine", "isolated", "expected"), [
    ("Shivaji statue", 0.96, False, "POST_CLOSURE_SPIKE"),
    ("Shivaji statue", 0.68, False, "CREATED_NEW"),
    ("Civil Hospital", 0.96, False, "CREATED_NEW"),
    ("Shivaji statue", 0.96, True, "CREATED_NEW"),
])
def test_repeat_pothole_after_closure(old_place, cosine, isolated, expected):
    now = datetime.now(timezone.utc)
    old = IncidentCandidate(
        incident_id="previous", incident_code="INC-2026-000094", taluka_id="T015",
        category_id="C001", status="CLOSED", centroid=_unit_at_cosine(cosine),
        created_at=now, resolved_at=now, locality=old_place, is_private_isolated=isolated,
    )
    result = decide_cluster(
        taluka_id="T015", category_id="C001", vector=[1.0, 0.0], occurred_at=now,
        active=[], recently_resolved=[old], sensitive=False, identity_hiding=False,
        locality="Shivaji statue",
    )
    assert result.reason_code == expected


def test_close_repeat_prefers_the_right_ward_over_near_identical_active_text():
    now = datetime.now(timezone.utc)
    props = dict(taluka_id="T015", category_id="C001", created_at=now)
    active = IncidentCandidate("active", "INC-2026-000200", status="OPEN", centroid=[1., 0.],
                               locality="Vishnupuri Ward 4", **props)
    closed = IncidentCandidate("closed", "INC-2026-000199", status="CLOSED", centroid=_unit_at_cosine(.91),
                               resolved_at=now, locality="Vishnupuri Ward 6", **props)
    decision = decide_cluster(
        taluka_id="T015", category_id="C001", vector=[1., 0.], occurred_at=now,
        active=[active], recently_resolved=[closed], locality="Vishnupuri प्रभाग ६",
        sensitive=False, identity_hiding=False,
    )
    assert places_conflict(active.locality, "Vishnupuri प्रभाग ६")
    assert not places_conflict(closed.locality, "Vishnupuri प्रभाग ६")
    assert (decision.action, decision.incident_id) == ("POST_CLOSURE_SPIKE", "closed")


@pytest.mark.parametrize("status", ["WAITING_ON_DEPT", "READY_FOR_CENTRAL_APPROVAL"])
def test_fresh_duplicate_road_report_links_late_incident_for_review(status):
    now = datetime.now(timezone.utc)
    decision = decide_cluster(
        taluka_id="T015", category_id="C001", vector=[1.0, 0.0],
        occurred_at=now, sensitive=False, identity_hiding=False, recently_resolved=[],
        active=[IncidentCandidate("old", "INC-2026-000001", "T015", "C001", status, [1.0, 0.0], now)],
    )
    assert decision.action == "CREATE_NEW"
    assert decision.reason_code == "CANDIDATE_RELATED"
    assert decision.candidate_incident_id == "old"
    assert decision.best_active_cosine == 1.0


@pytest.mark.parametrize("status", ["WAITING_ON_DEPT", "READY_FOR_CENTRAL_APPROVAL"])
def test_late_road_duplicate_auto_attaches_with_same_pin(status):
    now = datetime.now(timezone.utc)
    candidate = IncidentCandidate("old", "INC-2026-000001", "T015", "C001", status,
                                  [1.0, 0.0], now, pin=(19.15, 77.32))
    params = dict(taluka_id="T015", category_id="C001", vector=[1.0, 0.0],
                  occurred_at=now, sensitive=False, identity_hiding=False,
                  recently_resolved=[], active=[candidate])
    exact = decide_cluster(**params, pin=(19.15, 77.32))
    assert exact.reason_code == "ATTACHED_ACTIVE_WORK"
    assert exact.incident_id == "old"
    far = decide_cluster(**params, pin=(19.17, 77.32))
    assert far.reason_code == "CANDIDATE_RELATED"
