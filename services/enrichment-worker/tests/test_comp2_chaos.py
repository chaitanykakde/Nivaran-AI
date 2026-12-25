"""Chaos: DB-down fail-closed, advisory lock key stability, closure race decision."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [
    str(ROOT / "services" / "enrichment-worker"),
    str(ROOT / "packages" / "db"),
]

from incident_cluster import IncidentCandidate, decide_cluster
from nivaran_db.conn import DatabaseUnavailable, connect
from nivaran_db.locks import advisory_lock_key


def test_db_down_is_fail_closed():
    with pytest.raises(DatabaseUnavailable):
        with connect("postgresql://nivaran:bad@127.0.0.1:1/nivaran", connect_timeout=1):
            pass


def test_advisory_keys_differ_by_cluster():
    keys = {advisory_lock_key(f"T{i:03d}", "C003") for i in range(1, 17)}
    assert len(keys) == 16


def test_closure_race_creates_new_incident_not_reopen():
    now = datetime.now(timezone.utc)
    resolved = [
        IncidentCandidate(
            incident_id="old",
            incident_code="INC-2026-000009",
            taluka_id="T015",
            category_id="C003",
            status="RESOLVED",
            centroid=[1.0, 0.0],
            created_at=now - timedelta(days=2),
            resolved_at=now - timedelta(hours=1),
        )
    ]
    decision = decide_cluster(
        taluka_id="T015",
        category_id="C003",
        vector=[1.0, 0.0],
        occurred_at=now,
        active=[],
        recently_resolved=resolved,
        sensitive=False,
        identity_hiding=False,
        similarity_threshold=0.5,
    )
    assert decision.action == "POST_CLOSURE_SPIKE"
    assert decision.link_type == "POST_CLOSURE_SPIKE"
