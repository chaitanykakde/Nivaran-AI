"""Policy runtime can be enabled before the first supplied snapshot is activated."""

import importlib.util
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from test_policy_runtime import runtime  # noqa: F401 -- shared pytest fixture


def test_v1_enrichment_preserves_legacy_sla_until_v2_activation(runtime, monkeypatch):  # noqa: F811 -- pytest injects imported fixture
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(root / "packages/seed-data"))
    monkeypatch.syspath_prepend(str(root / "services/enrichment-worker"))
    monkeypatch.setenv("SEED_INCLUDE_HISTORY", "0")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "mock")
    monkeypatch.setenv("EMBEDDING_REQUIRE_NEURAL", "0")
    spec = importlib.util.spec_from_file_location(
        "v1_test_seed", root / "packages/seed-data/seed.py"
    )
    seed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed)
    seed.seed_database(root / "packages/seed-data/csv", os.environ["DATABASE_URL"])
    from enrichment_pipeline import EnrichmentPipeline
    from nivaran_contracts.messaging import (
        GrievanceSubmittedEvent,
        GrievanceSubmittedPayload,
    )

    submitted = datetime(2026, 12, 29, 3, 30, tzinfo=UTC)
    gid = "GRV-2026-000001"
    event = GrievanceSubmittedEvent(
        payload=GrievanceSubmittedPayload(
            grievance_id=gid,
            draft_id=str(uuid4()),
            category_id="C001",
            department_id="D001",
            broad_location_taluka="Nanded",
        )
    )
    with runtime() as db:
        db.execute(
            """INSERT INTO grievances(grievance_id,category_id,responsible_department_id,
            broad_location_taluka,scrubbed_summary,complaint_text,status,submitted_at)
            VALUES (%s,'C001','D001','Nanded','A pothole damages vehicles near Municipal School.',
            'A pothole damages vehicles near Municipal School.','SUBMITTED',%s)""",
            (gid, submitted),
        )
        EnrichmentPipeline().process_event(db, event, message_id=str(uuid4()))
        row = db.execute(
            "SELECT responsible_department_id,submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s",
            (gid,),
        ).fetchone()
        assert row["responsible_department_id"] == "D001"
        assert row["submitted_at"] == submitted
        assert row["sla_due_at"] == submitted + timedelta(days=5)
