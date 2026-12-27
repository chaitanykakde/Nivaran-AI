"""Async re-embed worker for RESOLVED tickets. Skips unchanged content_hash."""

from __future__ import annotations

import hashlib
import logging
import os
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for extra in (
    _ROOT / "packages" / "db",
    _ROOT / "packages" / "catalog",
    _ROOT / "services" / "workers",
    _ROOT / "services" / "enrichment-worker",
):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from embeddings import get_embedding_provider  # noqa: E402
from nivaran_catalog.pii_scrubber import scrub_text  # noqa: E402
from nivaran_db.conn import connect  # noqa: E402
from tiered_rag import to_pgvector_literal  # noqa: E402

logger = logging.getLogger("nivaran.reembed")
EMBEDDING_VERSION = os.environ.get("EMBEDDING_VERSION", "gemini-embedding-001-v1")


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def process_batch(limit: int = 10) -> int:
    provider = get_embedding_provider()
    done = 0
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT event_id, aggregate_id
            FROM outbox_events
            WHERE event_type = 'REEMBED_RESOLVED' AND status = 'PENDING'
              AND next_attempt_at <= NOW()
            ORDER BY created_at
            FOR UPDATE SKIP LOCKED
            LIMIT %s
            """,
            (limit,),
        ).fetchall()
        for event_id, gid in rows:
            g = conn.execute(
                """
                SELECT grievance_id, status, complaint_text, scrubbed_summary, resolution_text,
                       content_hash, embedding_version, sensitive, identity_hiding
                FROM grievances WHERE grievance_id = %s
                """,
                (gid,),
            ).fetchone()
            if g is None:
                conn.execute(
                    "UPDATE outbox_events SET status='FAILED', retry_count=retry_count+1 WHERE event_id=%s",
                    (event_id,),
                )
                continue
            record = g if isinstance(g, dict) else {
                "grievance_id": g[0], "status": g[1], "complaint_text": g[2],
                "scrubbed_summary": g[3], "resolution_text": g[4], "content_hash": g[5],
                "embedding_version": g[6], "sensitive": g[7], "identity_hiding": g[8],
            }
            if record["status"] not in ("RESOLVED", "CLOSED"):
                conn.execute(
                    "UPDATE outbox_events SET status='SENT', sent_at=NOW() WHERE event_id=%s",
                    (event_id,),
                )
                continue
            text = scrub_text(
                " ".join(
                    part for part in (
                        record.get("complaint_text") or record.get("scrubbed_summary") or "",
                        record.get("resolution_text") or "",
                    ) if part
                )
            )
            digest = content_hash(text)
            if record.get("content_hash") == digest and record.get("embedding_version") == EMBEDDING_VERSION:
                conn.execute(
                    "UPDATE outbox_events SET status='SENT', sent_at=NOW() WHERE event_id=%s",
                    (event_id,),
                )
                done += 1
                continue
            try:
                vector = provider.embed(text)
            except Exception:
                logger.exception("reembed failed grievance_id=%s", gid)
                conn.execute(
                    """
                    UPDATE outbox_events
                    SET retry_count = retry_count + 1,
                        next_attempt_at = NOW() + (INTERVAL '1 second' * LEAST(300, POWER(2, retry_count + 1)))
                    WHERE event_id = %s
                    """,
                    (event_id,),
                )
                continue
            conn.execute(
                """
                UPDATE grievances
                SET embedding = %s::vector, embedding_model = %s, embedding_version = %s,
                    content_hash = %s, updated_at = NOW()
                WHERE grievance_id = %s
                """,
                (
                    to_pgvector_literal(vector),
                    getattr(provider, "model", "gemini-embedding-001"),
                    EMBEDDING_VERSION,
                    digest,
                    gid,
                ),
            )
            conn.execute(
                """
                INSERT INTO audit_logs (actor, actor_type, actor_id, action, grievance_id, reason_code, metadata)
                VALUES ('SYSTEM_WORKER', 'SYSTEM_WORKER', 'reembed-worker', 'comp2.reembed', %s, 'REEMBED_RESOLVED', '{}'::jsonb)
                """,
                (gid,),
            )
            conn.execute(
                "UPDATE outbox_events SET status='SENT', sent_at=NOW() WHERE event_id=%s",
                (event_id,),
            )
            done += 1
    return done


def retry_degraded(limit: int = 10) -> int:
    """Retry queue for live rows left with NULL embeddings / DEGRADED_VECTOR."""
    provider = get_embedding_provider()
    done = 0
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT grievance_id, complaint_text, scrubbed_summary
            FROM grievances
            WHERE is_historical = FALSE
              AND (embedding IS NULL OR context_health = 'DEGRADED_VECTOR'
                   OR routing_reason_code = 'DEGRADED_VECTOR')
            ORDER BY updated_at
            LIMIT %s
            """,
            (limit,),
        ).fetchall()
        for row in rows:
            record = row if isinstance(row, dict) else {
                "grievance_id": row[0], "complaint_text": row[1], "scrubbed_summary": row[2],
            }
            gid = record["grievance_id"]
            text = scrub_text(record.get("complaint_text") or record.get("scrubbed_summary") or "")
            try:
                vector = provider.embed(text)
            except Exception:
                logger.exception("degraded retry failed grievance_id=%s", gid)
                continue
            conn.execute(
                """
                UPDATE grievances
                SET embedding = %s::vector, embedding_model = %s, embedding_version = %s,
                    content_hash = %s, context_health = CASE
                        WHEN context_health = 'DEGRADED_VECTOR' THEN 'OK' ELSE context_health END,
                    routing_reason_code = CASE
                        WHEN routing_reason_code = 'DEGRADED_VECTOR' THEN NULL ELSE routing_reason_code END,
                    updated_at = NOW()
                WHERE grievance_id = %s
                """,
                (
                    to_pgvector_literal(vector),
                    getattr(provider, "model", "gemini-embedding-001"),
                    EMBEDDING_VERSION,
                    content_hash(text),
                    gid,
                ),
            )
            done += 1
    return done


def main() -> int:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    once = os.environ.get("REEMBED_ONCE", "0") == "1"
    while True:
        n = process_batch()
        recovered = retry_degraded()
        logger.info("reembedded %s recovered_degraded %s", n, recovered)
        if once:
            return 0
        time.sleep(float(os.environ.get("REEMBED_POLL_SECONDS", "3")))


if __name__ == "__main__":
    raise SystemExit(main())
