"""Nivaran AI Part 2 worker entrypoint.

Wires the SQS consumer to the enrichment pipeline:

    SQS grievance.submitted  ->  GrievanceConsumer  ->  GrievancePipeline

Run modes (env-gated, nothing external touched by default):
  * ``WORKER_SQS_ENABLED=0`` (default) — uses the in-memory queue stub. Safe for
    local smoke tests; the loop exits once the stub is drained.
  * ``WORKER_SQS_ENABLED=1`` — connects to the real SQS queue
    (``SQS_GRIEVANCE_SUBMITTED_URL``) via boto3 and long-polls forever.

Each event is processed inside a DB-gated connection: when Postgres is reachable
the DB-backed stages run; otherwise they skip and the pipeline still completes.
"""

from __future__ import annotations

import logging
import os
import signal
import sys
from pathlib import Path

# Flat-module layout (mirrors services/intake-agent): the package dir is on
# sys.path so modules import as top-level names.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from consumer import GrievanceConsumer, InMemoryQueue, SqsQueue  # noqa: E402
from db import connect as db_connect  # noqa: E402
from pipeline import GrievancePipeline  # noqa: E402
from settings import WorkerSettings  # noqa: E402

logger = logging.getLogger("nivaran.workers")

_SHUTDOWN = False


def _install_signal_handlers() -> None:  # pragma: no cover - runtime only
    def _handler(signum, _frame):
        global _SHUTDOWN
        _SHUTDOWN = True
        logger.info("received signal %s; shutting down after current batch", signum)

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handler)
        except (ValueError, OSError):
            pass


def build_handler(pipeline: GrievancePipeline):
    """Return a consumer Handler that runs the pipeline inside a DB-gated conn."""

    def handle(event) -> None:
        with db_connect() as conn:
            result = pipeline.process(event, conn=conn)
            logger.info(
                "processed %s: policy=%s incident=%s sandboxed=%s precedents=%d",
                result.grievance_id,
                "human_review" if result.policy.requires_human_review else "auto_ok",
                result.incident_id,
                result.dispatch_sandboxed,
                len(result.precedents),
            )

    return handle


def main() -> int:
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO"),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    settings = WorkerSettings.from_env()
    pipeline = GrievancePipeline(settings=settings)
    handler = build_handler(pipeline)

    if settings.sqs_enabled:
        if not settings.queue_url:
            logger.error("WORKER_SQS_ENABLED=1 but SQS_GRIEVANCE_SUBMITTED_URL is unset")
            return 2
        queue = SqsQueue(
            queue_url=settings.queue_url,
            region=settings.region,
            visibility_timeout=settings.visibility_timeout,
        )
        consumer = GrievanceConsumer(queue, handler)
        _install_signal_handlers()
        logger.info("consuming %s (region=%s)", settings.queue_url, settings.region)
        while not _SHUTDOWN:  # pragma: no cover - long-poll loop
            consumer.run_once(
                max_messages=settings.max_messages,
                wait_time_seconds=settings.wait_time_seconds,
            )
        return 0

    # Offline/local mode: drain the in-memory stub (empty by default) and exit.
    logger.info("WORKER_SQS_ENABLED=0 — in-memory stub mode; nothing to consume")
    queue = InMemoryQueue()
    consumer = GrievanceConsumer(queue, handler)
    consumer.drain()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
