"""Pipeline orchestration — offline (conn=None) end-to-end, plus DB integration."""

from __future__ import annotations

from conftest import db_required, make_event

from embeddings import MockEmbeddingProvider
from outbox import SafeOutbox
from pipeline import GrievancePipeline
from settings import WorkerSettings


def _pipeline(outbox=None):
    return GrievancePipeline(
        settings=WorkerSettings.from_env(),
        embedding_provider=MockEmbeddingProvider(),
        outbox=outbox or SafeOutbox(),
    )


def test_offline_pipeline_runs_all_stages_and_sandboxes_dispatch():
    outbox = SafeOutbox()
    result = _pipeline(outbox).process(make_event(category_id="C002"), conn=None)
    # All five audited stages ran.
    assert result.audit_actions == [
        "part2.policy_gate",
        "part2.rag_precedents",
        "part2.sla_scored",
        "part2.outbox_dispatch",
    ]
    # Offline: department treated as mock -> sandboxed send (never external).
    assert result.dispatch_sandboxed is True
    assert len(outbox.sandboxed_log) == 1
    # Normal category -> auto-close allowed.
    assert result.policy.auto_close_allowed is True
    assert result.sla is not None
    assert result.incident_id is not None


def test_offline_locked_category_blocks_auto_close():
    result = _pipeline().process(make_event(category_id="C010"), conn=None)
    assert result.policy.requires_human_review is True
    assert result.policy.auto_close_allowed is False


def test_offline_sensitive_payload_blocks_auto_close():
    event = make_event(category_id="C003", sensitive=True)
    result = _pipeline().process(event, conn=None)
    assert result.policy.auto_close_allowed is False
    assert result.policy.masked_relay_required is True


# --- DB-backed integration (skips cleanly without a seeded Postgres) ------


@db_required
def test_db_pipeline_persists_embedding_and_audit_rows():
    from db import connect

    event = make_event(
        grievance_id="GRV-TEST-PIPE-1", category_id="C001", department_id="D001"
    )
    with connect() as conn:
        assert conn is not None
        # Clean any prior test row so the UPDATE path is observable.
        conn.execute("DELETE FROM grievances WHERE grievance_id = %s", (event.payload.grievance_id,))
        conn.execute(
            """
            INSERT INTO grievances (grievance_id, category_id, responsible_department_id,
                                    status, broad_location_taluka, priority,
                                    sensitive, identity_hiding, submitted_at)
            VALUES (%s, %s, %s, 'SUBMITTED', %s, 'MEDIUM', false, false, now())
            """,
            (
                event.payload.grievance_id,
                str(event.payload.category_id),
                str(event.payload.department_id),
                "Shrirampur",
            ),
        )
        before = conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]

        result = _pipeline().process(event, conn=conn)

        emb = conn.execute(
            "SELECT embedding IS NOT NULL FROM grievances WHERE grievance_id = %s",
            (event.payload.grievance_id,),
        ).fetchone()[0]
        after = conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]

        assert emb is True  # embedding backfilled
        assert after - before == 4  # one audit row per pipeline stage
        assert result.dispatch_sandboxed is True  # seeded depts are is_real_contact=False

        # cleanup
        conn.execute("DELETE FROM grievances WHERE grievance_id = %s", (event.payload.grievance_id,))
        conn.execute(
            "DELETE FROM audit_logs WHERE grievance_id = %s", (event.payload.grievance_id,)
        )
