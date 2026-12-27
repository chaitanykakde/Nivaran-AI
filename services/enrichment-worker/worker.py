"""Component 2 SQS worker. Never ACK when the database write fails."""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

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


def main() -> int:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    sqs_enabled = os.environ.get("WORKER_SQS_ENABLED", "0") == "1"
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
