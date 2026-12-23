"""Test bootstrap for the workers suite.

Puts the workers package dir on ``sys.path`` so modules import as top-level
(``import consumer`` etc.), mirroring ``services/intake-agent/tests``. Also
forces deterministic/offline defaults so the suite never reaches AWS.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

WORKERS_DIR = Path(__file__).resolve().parents[1]
if str(WORKERS_DIR) not in sys.path:
    sys.path.insert(0, str(WORKERS_DIR))

# Deterministic offline defaults (never hit real SQS / a specific provider).
os.environ.setdefault("WORKER_SQS_ENABLED", "0")
os.environ.setdefault("EMBEDDING_PROVIDER", "mock")


def _dsn() -> str:
    return os.environ.get(
        "DATABASE_URL",
        "postgresql://nivaran:nivaran_dev_only@localhost:5433/nivaran",
    ).replace("postgresql+psycopg://", "postgresql://")


def _db_ready() -> bool:
    try:
        import psycopg
    except Exception:
        return False
    try:
        with psycopg.connect(_dsn(), connect_timeout=3) as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False


db_required = pytest.mark.skipif(
    not _db_ready(), reason="seeded local Postgres is not available"
)


def make_event(
    *,
    grievance_id: str = "GRV-2025-000001",
    category_id: str = "C001",
    department_id: str = "D001",
    taluka: str | None = "Shrirampur",
    priority: str = "MEDIUM",
    sensitive: bool = False,
    identity_hiding: bool = False,
    event_id: str | None = None,
):
    """Build a GrievanceSubmittedEvent for tests."""
    from nivaran_contracts import GrievanceSubmittedEvent, GrievanceSubmittedPayload

    payload = GrievanceSubmittedPayload(
        grievance_id=grievance_id,
        draft_id="draft-" + grievance_id,
        category_id=category_id,
        department_id=department_id,
        broad_location_taluka=taluka,
        priority=priority,
        sensitive=sensitive,
        identity_hiding=identity_hiding,
    )
    kwargs = {"payload": payload, "occurred_at": datetime.now(timezone.utc)}
    if event_id is not None:
        kwargs["event_id"] = event_id
    return GrievanceSubmittedEvent(**kwargs)
