"""3-factor clustering: near-duplicates link under one #INC, distinct #GRV ids kept."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from clustering import GrievanceCandidate, cluster_candidates, make_incident_id
from embeddings import MockEmbeddingProvider

PROVIDER = MockEmbeddingProvider()
T0 = datetime(2025, 6, 1, 9, 0, tzinfo=timezone.utc)


def _cand(gid, text, taluka, at, status="SUBMITTED"):
    return GrievanceCandidate(
        grievance_id=gid,
        taluka=taluka,
        submitted_at=at,
        vector=PROVIDER.embed(text),
        status=status,
    )


def test_incident_id_format():
    assert make_incident_id(7, year=2025) == "INC-2025-000007"


def test_near_duplicates_in_same_taluka_and_window_link_under_one_incident():
    a = _cand("GRV-2025-000100", "water pipeline burst near main road ward 4", "Rahata", T0)
    b = _cand(
        "GRV-2025-000101",
        "water pipeline burst on main road ward 4",
        "Rahata",
        T0 + timedelta(hours=5),
    )
    assignment = cluster_candidates(
        [a, b], similarity_threshold=0.6, window_hours=72
    )
    inc_a = assignment["GRV-2025-000100"]
    inc_b = assignment["GRV-2025-000101"]
    # Same incident, but each citizen keeps their own #GRV id.
    assert inc_a.incident_id == inc_b.incident_id
    assert set(inc_a.grievance_ids) == {"GRV-2025-000100", "GRV-2025-000101"}
    assert inc_a.is_shared is True


def test_dissimilar_topic_does_not_link():
    a = _cand("GRV-2025-000100", "water pipeline burst near main road", "Rahata", T0)
    c = _cand(
        "GRV-2025-000102",
        "bribe demanded for ration card approval",
        "Rahata",
        T0 + timedelta(hours=1),
    )
    assignment = cluster_candidates([a, c], similarity_threshold=0.6, window_hours=72)
    assert assignment["GRV-2025-000100"].incident_id != assignment["GRV-2025-000102"].incident_id


def test_different_taluka_does_not_link_even_if_similar():
    a = _cand("GRV-2025-000100", "water pipeline burst near main road", "Rahata", T0)
    b = _cand(
        "GRV-2025-000103",
        "water pipeline burst near main road",
        "Shrirampur",
        T0 + timedelta(hours=1),
    )
    assignment = cluster_candidates([a, b], similarity_threshold=0.6, window_hours=72)
    assert assignment["GRV-2025-000100"].incident_id != assignment["GRV-2025-000103"].incident_id


def test_outside_time_window_does_not_link():
    a = _cand("GRV-2025-000100", "water pipeline burst near main road", "Rahata", T0)
    b = _cand(
        "GRV-2025-000104",
        "water pipeline burst near main road",
        "Rahata",
        T0 + timedelta(hours=200),
    )
    assignment = cluster_candidates([a, b], similarity_threshold=0.6, window_hours=72)
    assert assignment["GRV-2025-000100"].incident_id != assignment["GRV-2025-000104"].incident_id


def test_inactive_grievances_are_skipped():
    a = _cand("GRV-2025-000100", "pothole on highway", "Rahata", T0, status="CLOSED")
    assignment = cluster_candidates([a], similarity_threshold=0.6, window_hours=72)
    assert assignment == {}  # closed grievances are not clustered


def test_near_taluka_mapping_allows_link():
    a = _cand("GRV-2025-000100", "transformer blast power outage", "Rahata", T0)
    b = _cand(
        "GRV-2025-000105",
        "transformer blast power outage",
        "Loni",
        T0 + timedelta(hours=2),
    )
    near = {"Rahata": {"Loni"}}
    assignment = cluster_candidates(
        [a, b], similarity_threshold=0.6, window_hours=72, near_talukas=near
    )
    assert assignment["GRV-2025-000100"].incident_id == assignment["GRV-2025-000105"].incident_id
