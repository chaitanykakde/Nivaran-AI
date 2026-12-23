"""Thin DB-gated connection helper.

All database work in this package goes through :func:`connect`, which returns
``None`` whenever psycopg is missing, no DSN is configured, or the server is
unreachable. Callers treat ``None`` as "skip the DB-backed branch" so that unit
tests run fully offline (mirrors ``services/intake-agent/tests/test_catalog.py``).
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from settings import database_url


def db_available(dsn: str | None = None, connect_timeout: int = 3) -> bool:
    """Best-effort probe: is a seeded Postgres actually reachable?"""
    dsn = dsn or database_url()
    if not dsn:
        return False
    try:
        import psycopg  # noqa: F401
    except Exception:
        return False
    try:
        with __import__("psycopg").connect(dsn, connect_timeout=connect_timeout) as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        return False


@contextmanager
def connect(dsn: str | None = None, connect_timeout: int = 5) -> Iterator[Any | None]:
    """Yield a live psycopg connection, or ``None`` when the DB is unavailable.

    Usage::

        with connect() as conn:
            if conn is None:
                return  # DB-gated: skip cleanly
            ...
    """
    dsn = dsn or database_url()
    if not dsn:
        yield None
        return
    try:
        import psycopg
    except Exception:
        yield None
        return
    try:
        conn = psycopg.connect(dsn, connect_timeout=connect_timeout)
    except Exception:
        yield None
        return
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


__all__ = ["connect", "db_available"]
