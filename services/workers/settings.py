"""Env-driven configuration for the Part 2 workers.

Everything is read from the environment so there are no hardcoded AWS account
IDs, profiles, or secrets (CLAUDE.md reproducibility rule). All toggles default
to the safe/offline value so the unit suite runs deterministically.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _normalize_dsn(raw: str) -> str:
    # SQLAlchemy-style DSNs (postgresql+psycopg://) -> plain libpq DSN for psycopg.connect.
    return (
        raw.replace("postgresql+psycopg://", "postgresql://")
        .replace("postgresql+psycopg2://", "postgresql://")
    )


def database_url() -> str:
    """Return the normalized DSN (mirrors ``services/intake-agent.default_dsn``).

    Honors ``DATABASE_URL`` first, then discrete ``POSTGRES_*`` vars, else the
    known local dev DSN. A DSN is always returned; callers still probe
    connectivity (see :mod:`db`) and SKIP cleanly when the server is unreachable,
    so this never forces a network dependency on the offline unit suite.
    """
    env = os.environ.get("DATABASE_URL") or os.environ.get("CATALOG_DATABASE_URL")
    if env:
        return _normalize_dsn(env)
    host = os.environ.get("POSTGRES_HOST", "localhost")
    port = os.environ.get("POSTGRES_PORT", "5433")
    db = os.environ.get("POSTGRES_DB", "nivaran")
    user = os.environ.get("POSTGRES_USER", "nivaran")
    password = os.environ.get("POSTGRES_PASSWORD", "nivaran_dev_only")
    return f"postgresql://{user}:{password}@{host}:{port}/{db}"


@dataclass(frozen=True)
class WorkerSettings:
    """Immutable snapshot of worker configuration."""

    # --- SQS ---------------------------------------------------------------
    sqs_enabled: bool
    queue_url: str | None
    dlq_url: str | None
    region: str
    max_messages: int
    wait_time_seconds: int  # long-poll
    visibility_timeout: int

    # --- Embeddings --------------------------------------------------------
    embedding_provider: str
    embedding_dim: int

    # --- Clustering --------------------------------------------------------
    cluster_similarity_threshold: float
    cluster_window_hours: int

    # --- RAG ---------------------------------------------------------------
    rag_top_k: int

    @classmethod
    def from_env(cls) -> "WorkerSettings":
        return cls(
            sqs_enabled=_env_bool("WORKER_SQS_ENABLED", default=False),
            queue_url=os.environ.get("SQS_GRIEVANCE_SUBMITTED_URL") or None,
            dlq_url=os.environ.get("SQS_GRIEVANCE_DLQ_URL") or None,
            region=os.environ.get("AWS_REGION")
            or os.environ.get("AWS_DEFAULT_REGION")
            or "ap-south-1",
            max_messages=int(os.environ.get("WORKER_SQS_MAX_MESSAGES", "10")),
            wait_time_seconds=int(os.environ.get("WORKER_SQS_WAIT_SECONDS", "20")),
            visibility_timeout=int(os.environ.get("WORKER_SQS_VISIBILITY", "60")),
            embedding_provider=os.environ.get("EMBEDDING_PROVIDER", "mock").strip().lower(),
            embedding_dim=int(os.environ.get("EMBEDDING_DIM", "1536")),
            cluster_similarity_threshold=float(
                os.environ.get("CLUSTER_SIMILARITY_THRESHOLD", "0.86")
            ),
            cluster_window_hours=int(os.environ.get("CLUSTER_WINDOW_HOURS", "72")),
            rag_top_k=int(os.environ.get("RAG_TOP_K", "5")),
        )


__all__ = ["WorkerSettings", "database_url"]
