"""Component 2 SQS worker. Never ACK when the database write fails."""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parents[1]
for extra in (
    _HERE,
    _ROOT / "packages" / "db",
    _ROOT / "packages" / "catalog",
    _ROOT / "services" / "workers",
    _ROOT / "packages" / "contracts",
):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from consumer import GrievanceConsumer, InMemoryQueue, SqsQueue, parse_event  # noqa: E402
from nivaran_db.conn import DatabaseUnavailable, connect  # noqa: E402
from enrichment_pipeline import EnrichmentPipeline  # noqa: E402

logger = logging.getLogger("nivaran.enrichment")


def handle_message_body(body: str, message_id: str) -> None:
    event = parse_event(body)
    pipeline = EnrichmentPipeline()
    with connect() as conn:
        conn.row_factory = __import__("psycopg").rows.dict_row
        result = pipeline.process_event(conn, event, message_id=message_id)
        logger.info(
            "enriched grievance_id=%s incident_id=%s health=%s duplicate=%s",
            result.grievance_id,
            result.incident_code,
            result.context_health,
            result.duplicate,
        )


def _load_local_catalog():
    from nivaran_catalog.provider import load_catalog_from_db

    with connect() as conn:
        return load_catalog_from_db(conn)


@lru_cache(maxsize=1)
def _get_local_pipeline():
    from nivaran_catalog.provider import CatalogProvider

    return EnrichmentPipeline(catalog=CatalogProvider(db_loader=_load_local_catalog,ttl_seconds=45))


def process_local_submissions(limit: int = 20) -> int:
    """Consume the local PostgreSQL outbox using the same enrichment transaction."""
    from psycopg.rows import dict_row

    if urlsplit(os.getenv("DATABASE_URL", "")).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise RuntimeError("Local submission processing requires a loopback database")
    pipeline = _get_local_pipeline()
    with connect() as conn:
        conn.row_factory = dict_row
        rows = conn.execute(
            """SELECT event_id,payload FROM outbox_events
               WHERE event_type='grievance.submitted' AND status='PENDING' AND next_attempt_at<=now()
               ORDER BY created_at LIMIT %s FOR UPDATE SKIP LOCKED""", (limit,),
        ).fetchall()
        for row in rows:
            message_id = str(row["event_id"])
            try:
                with conn.transaction():
                    body = row["payload"] if isinstance(row["payload"], str) else json.dumps(row["payload"])
                    pipeline.process_event(conn, parse_event(body), message_id=message_id)
                    conn.execute("UPDATE outbox_events SET status='SENT',sent_at=now() WHERE event_id=%s", (message_id,))
            except Exception:
                logger.exception("Local enrichment failed for outbox event %s", message_id)
                conn.execute(
                    """UPDATE outbox_events SET retry_count=retry_count+1,next_attempt_at=now()+interval '30 seconds'
                       WHERE event_id=%s""", (message_id,),
                )
        return len(rows)


def main() -> int:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    sqs_enabled = os.environ.get("WORKER_SQS_ENABLED", "0") == "1"
    if not sqs_enabled and os.getenv("NIVARAN_LOCAL_SUBMISSION_OUTBOX") == "1":
        while True:
            processed = process_local_submissions()
            if os.getenv("ENRICHMENT_ONCE") == "1":
                return 0
            if not processed:
                time.sleep(2)
    pipeline_handler_queue = None
    if sqs_enabled:
        url = os.environ.get("SQS_GRIEVANCE_SUBMITTED_URL")
        if not url:
            logger.error("SQS_GRIEVANCE_SUBMITTED_URL unset")
            return 2
        queue = SqsQueue(url, os.environ.get("AWS_REGION", "ap-south-1"))
    else:
        queue = InMemoryQueue()

    def handler(event) -> None:
        # Consumer currently passes the event; production path uses handle_message_body.
        handle_message_body(event.model_dump_json(), event.event_id)

    consumer = GrievanceConsumer(queue, handler)
    if not sqs_enabled:
        consumer.drain()
        return 0
    while True:
        try:
            consumer.run_once()
        except DatabaseUnavailable:
            logger.exception("database unavailable; messages left on queue")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
