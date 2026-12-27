"""Fail-closed Postgres connections. Missing DB is an error, never a skip."""

from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Any, Iterator


class DatabaseUnavailable(RuntimeError):
    """Raised when Postgres cannot be reached. Callers must not ACK work."""


def normalize_dsn(raw: str) -> str:
    return (
        raw.replace("postgresql+psycopg://", "postgresql://")
        .replace("postgresql+psycopg2://", "postgresql://")
    )


def dsn_from_env() -> str:
    env = os.environ.get("DATABASE_URL") or os.environ.get("CATALOG_DATABASE_URL")
    if env:
        return normalize_dsn(env)
    host = os.environ.get("POSTGRES_HOST", "localhost")
    port = os.environ.get("POSTGRES_PORT", "5433")
    db = os.environ.get("POSTGRES_DB", "nivaran")
    user = os.environ.get("POSTGRES_USER", "nivaran")
    password = os.environ.get("POSTGRES_PASSWORD", "nivaran_dev_only")
    return f"postgresql://{user}:{password}@{host}:{port}/{db}"


@contextmanager
def connect(dsn: str | None = None, *, connect_timeout: int = 5) -> Iterator[Any]:
    """Yield a live connection or raise DatabaseUnavailable."""
    try:
        import psycopg
    except Exception as exc:  # pragma: no cover
        raise DatabaseUnavailable("psycopg is not installed") from exc
    target = normalize_dsn(dsn) if dsn else dsn_from_env()
    try:
        kwargs = {"connect_timeout": connect_timeout}
        if os.environ.get("PGBOUNCER", "0") == "1":
            # Transaction pooling cannot keep prepared statements across checkouts.
            kwargs["prepare_threshold"] = None
        conn = psycopg.connect(target, **kwargs)
    except Exception as exc:
        raise DatabaseUnavailable(f"postgres unreachable: {exc}") from exc
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def require_connect(dsn: str | None = None, *, connect_timeout: int = 5):
    return connect(dsn, connect_timeout=connect_timeout)
