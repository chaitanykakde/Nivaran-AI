"""Deterministic advisory-lock keys for (taluka_id, category_id)."""

from __future__ import annotations

import hashlib


def advisory_lock_key(taluka_id: str, category_id: str) -> int:
    """Stable signed 32-bit key for pg_advisory_xact_lock."""
    digest = hashlib.blake2b(f"{taluka_id}:{category_id}".encode("utf-8"), digest_size=4).digest()
    value = int.from_bytes(digest, "big", signed=False)
    # pg_advisory_xact_lock(int) accepts signed 32-bit.
    if value >= 2**31:
        value -= 2**32
    return value


def advisory_xact_lock(conn, taluka_id: str, category_id: str) -> None:
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (advisory_lock_key(taluka_id, category_id),))
