"""Postgres integration + chaos tests. Skip when local DB is down."""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for extra in (
    ROOT / "services" / "workers",
    ROOT / "packages" / "contracts",
    ROOT / "packages" / "db",
    ROOT / "packages" / "catalog",
    ROOT / "services" / "sla-watchdog",
    ROOT / "services" / "outbox-dispatcher",
    ROOT / "services" / "routing-worker",
    ROOT / "services" / "enrichment-worker",
    Path(__file__).resolve().parent,
):
    sys.path.insert(0, str(extra))


def _dsn() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql://nivaran:nivaran_dev_only@localhost:5433/nivaran",
    ).replace("postgresql+psycopg://", "postgresql://")


def _db_ready() -> bool:
    try:
        import psycopg
        with psycopg.connect(_dsn(), connect_timeout=2) as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_ready(), reason="local Postgres is not available")


def _conn():
    import psycopg
    from psycopg.rows import dict_row

    return psycopg.connect(_dsn(), row_factory=dict_row)


def test_seed_counts_direct():
    with _conn() as conn:
        deps = conn.execute("SELECT COUNT(*) AS n FROM department_directory").fetchone()["n"]
        cats = conn.execute("SELECT COUNT(*) AS n FROM category_master").fetchone()["n"]
        talukas = conn.execute("SELECT COUNT(*) AS n FROM talukas").fetchone()["n"]
        hist = conn.execute("SELECT COUNT(*) AS n FROM grievances WHERE is_historical").fetchone()["n"]
        officers = conn.execute("SELECT COUNT(*) AS n FROM officer_accounts").fetchone()["n"]
        rag = conn.execute(
            """
            SELECT COUNT(*) AS n FROM grievances
            WHERE status IN ('RESOLVED','CLOSED') AND sensitive = FALSE AND identity_hiding = FALSE
            """
        ).fetchone()["n"]
    assert deps == 20
    assert cats == 30
    assert talukas == 16
    assert hist == 800
    assert officers == 21
    # 496 resolved/closed fixture rows; public RAG subset excludes sensitive/identity_hiding.
    assert rag >= 1


def test_duplicate_processed_message_is_noop():
    from enrichment_pipeline import EnrichmentPipeline
    from conftest_event import make_event

    gid = "GRV-2026-900001"
    with _conn() as conn:
        conn.execute("DELETE FROM outbox_events WHERE aggregate_id = %s", (gid,))
        conn.execute("DELETE FROM processed_messages WHERE idempotency_key LIKE %s", (f"enrich:{gid}:%",))
        conn.execute("DELETE FROM grievances WHERE grievance_id = %s", (gid,))
        conn.execute(
            """
            INSERT INTO grievances (grievance_id, category_id, responsible_department_id,
                                    broad_location_taluka, status, scrubbed_summary, complaint_text)
            VALUES (%s, 'C003', 'D002', 'Nanded', 'SUBMITTED', 'pipe leak', 'pipe leak near nanded')
            """,
            (gid,),
        )
        conn.commit()
        event = make_event(grievance_id=gid, category_id="C003", department_id="D002", taluka="Nanded")
        pipe = EnrichmentPipeline()
        first = pipe.process_event(conn, event, message_id="mid-dup-1")
        conn.commit()
        second = pipe.process_event(conn, event, message_id="mid-dup-1")
        conn.commit()
        incidents = conn.execute(
            "SELECT COUNT(*) AS n FROM grievances WHERE grievance_id = %s AND incident_id IS NOT NULL",
            (gid,),
        ).fetchone()["n"]
    assert first.duplicate is False
    assert second.duplicate is True
    assert incidents == 1


def test_db_down_raises():
    from nivaran_db.conn import DatabaseUnavailable, connect

    with pytest.raises(DatabaseUnavailable):
        with connect("postgresql://nivaran:bad@127.0.0.1:1/nivaran", connect_timeout=1):
            pass


def test_audit_logs_are_append_only():
    with _conn() as conn:
        conn.execute(
            """
            INSERT INTO audit_logs (actor, actor_type, actor_id, action, metadata)
            VALUES ('AI_SYSTEM', 'AI_SYSTEM', 'test', 'test.append', '{}'::jsonb)
            """
        )
        conn.commit()
        with pytest.raises(Exception):
            conn.execute("UPDATE audit_logs SET action = 'mutated' WHERE action = 'test.append'")
            conn.commit()
        conn.rollback()
