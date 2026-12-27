"""Idempotent SQS consumer for ``grievance.submitted``.

Responsibilities:
  * Long-poll the queue (real boto3 SQS when ``WORKER_SQS_ENABLED=1``; an
    in-memory stub otherwise — NO boto3 import or AWS call on the stub path).
  * Parse each body into a :class:`GrievanceSubmittedEvent`.
  * Deduplicate by ``event_id`` (and ``grievance_id``) so reprocessing a
    redelivered message is a harmless no-op (the handler runs at most once).
  * Delete a message only after its handler succeeds. If the handler raises, the
    message is left on the queue; SQS redelivers it and, past
    ``maxReceiveCount=3``, the redrive policy routes it to the DLQ.
  * Do NO work on passive/idle sweeps (an empty receive simply returns 0).

There are no LLM calls here; the consumer only decodes and dispatches.
"""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Protocol

try:
    from nivaran_contracts import GrievanceSubmittedEvent
except Exception:  # pragma: no cover
    GrievanceSubmittedEvent = None  # type: ignore[assignment]


@dataclass
class QueueMessage:
    """Transport-agnostic message envelope."""

    body: str
    receipt_handle: str
    message_id: str = ""
    receive_count: int = 1


class MessageQueue(Protocol):
    """Minimal queue surface the consumer depends on."""

    def receive(self, max_messages: int, wait_time_seconds: int) -> list[QueueMessage]: ...

    def delete(self, receipt_handle: str) -> None: ...


# --- In-memory stub (tests / local, no boto3) -----------------------------


@dataclass
class InMemoryQueue:
    """A deterministic local queue stub mimicking SQS receive/delete + DLQ.

    ``send`` enqueues; ``receive`` returns the next batch and tracks per-message
    receive counts; ``delete`` removes it. A message not deleted after
    ``max_receive_count`` deliveries is moved to :attr:`dlq` (redrive emulation).
    """

    max_receive_count: int = 3
    _queue: deque[QueueMessage] = field(default_factory=deque)
    _inflight: dict[str, QueueMessage] = field(default_factory=dict)
    dlq: list[QueueMessage] = field(default_factory=list)
    _counter: int = 0

    def send(self, body: str) -> str:
        self._counter += 1
        msg = QueueMessage(
            body=body,
            receipt_handle=f"rh-{self._counter}",
            message_id=f"mid-{self._counter}",
            receive_count=0,
        )
        self._queue.append(msg)
        return msg.message_id

    def receive(self, max_messages: int = 10, wait_time_seconds: int = 0) -> list[QueueMessage]:
        batch: list[QueueMessage] = []
        while self._queue and len(batch) < max_messages:
            msg = self._queue.popleft()
            msg.receive_count += 1
            self._inflight[msg.receipt_handle] = msg
            batch.append(msg)
        return batch

    def delete(self, receipt_handle: str) -> None:
        self._inflight.pop(receipt_handle, None)

    def requeue_inflight(self) -> None:
        """Simulate SQS visibility-timeout expiry: undeleted msgs come back,
        or move to the DLQ once past ``max_receive_count``."""
        for msg in list(self._inflight.values()):
            self._inflight.pop(msg.receipt_handle, None)
            if msg.receive_count >= self.max_receive_count:
                self.dlq.append(msg)
            else:
                self._queue.append(msg)

    @property
    def depth(self) -> int:
        return len(self._queue)


# --- Real SQS queue (boto3, lazily imported) ------------------------------


class SqsQueue:
    """boto3-backed SQS queue. Instantiated only when ``WORKER_SQS_ENABLED=1``."""

    def __init__(self, queue_url: str, region: str, visibility_timeout: int = 60) -> None:
        import boto3  # lazy: never imported on the offline/test path

        self._client = boto3.client("sqs", region_name=region)
        self._queue_url = queue_url
        self._visibility_timeout = visibility_timeout

    def receive(self, max_messages: int = 10, wait_time_seconds: int = 20) -> list[QueueMessage]:
        resp = self._client.receive_message(
            QueueUrl=self._queue_url,
            MaxNumberOfMessages=min(max(max_messages, 1), 10),
            WaitTimeSeconds=wait_time_seconds,  # long-poll
            VisibilityTimeout=self._visibility_timeout,
            AttributeNames=["ApproximateReceiveCount"],
        )
        out: list[QueueMessage] = []
        for m in resp.get("Messages", []):
            out.append(
                QueueMessage(
                    body=m["Body"],
                    receipt_handle=m["ReceiptHandle"],
                    message_id=m.get("MessageId", ""),
                    receive_count=int(
                        m.get("Attributes", {}).get("ApproximateReceiveCount", "1")
                    ),
                )
            )
        return out

    def delete(self, receipt_handle: str) -> None:
        self._client.delete_message(QueueUrl=self._queue_url, ReceiptHandle=receipt_handle)


# --- Consumer -------------------------------------------------------------

Handler = Callable[["GrievanceSubmittedEvent"], None]


def parse_event(body: str) -> "GrievanceSubmittedEvent":
    """Decode an SQS body into a validated event."""
    data = json.loads(body)
    if GrievanceSubmittedEvent is None:  # pragma: no cover
        raise RuntimeError("nivaran_contracts not importable")
    return GrievanceSubmittedEvent.model_validate(data)


@dataclass
class ConsumerStats:
    received: int = 0
    processed: int = 0  # handler actually ran
    duplicates: int = 0  # skipped as already-done
    deleted: int = 0
    failed: int = 0  # handler raised -> left for redrive


class GrievanceConsumer:
    """Idempotent dispatcher over a :class:`MessageQueue`."""

    def __init__(self, queue: MessageQueue, handler: Handler) -> None:
        self._queue = queue
        self._handler = handler
        self._seen_events: set[str] = set()
        self._seen_grievances: set[str] = set()
        self.stats = ConsumerStats()

    def _already_done(self, event: "GrievanceSubmittedEvent") -> bool:
        return (
            event.event_id in self._seen_events
            or event.payload.grievance_id in self._seen_grievances
        )

    def _mark_done(self, event: "GrievanceSubmittedEvent") -> None:
        self._seen_events.add(event.event_id)
        self._seen_grievances.add(event.payload.grievance_id)

    def handle_message(self, message: QueueMessage) -> None:
        """Process one message: parse, dedupe, run handler, delete on success.

        On a handler exception the message is NOT deleted (so SQS can redrive it
        to the DLQ) and the exception propagates to the batch loop.
        """
        event = parse_event(message.body)

        if self._already_done(event):
            # Redelivered after we already processed it: delete without re-running.
            self.stats.duplicates += 1
            self._queue.delete(message.receipt_handle)
            self.stats.deleted += 1
            return

        # Run the work. If this raises, we deliberately do not delete.
        self._handler(event)

        self._mark_done(event)
        self.stats.processed += 1
        self._queue.delete(message.receipt_handle)
        self.stats.deleted += 1

    def run_once(self, max_messages: int = 10, wait_time_seconds: int = 20) -> int:
        """Receive and process one batch. Returns the number of messages received.

        A failing handler is caught per-message so one poison message does not
        stop the batch; the message stays on the queue for redrive. Returns 0 on
        an idle sweep (no work performed).
        """
        batch = self._queue.receive(max_messages, wait_time_seconds)
        self.stats.received += len(batch)
        for message in batch:
            try:
                self.handle_message(message)
            except Exception:
                # Left undeleted on purpose -> SQS redelivers, then DLQ after
                # maxReceiveCount. Count it and continue the batch.
                self.stats.failed += 1
        return len(batch)

    def drain(self, max_batches: int = 100) -> ConsumerStats:
        """Process batches until the queue is idle (test/local convenience)."""
        for _ in range(max_batches):
            if self.run_once(wait_time_seconds=0) == 0:
                break
        return self.stats


__all__ = [
    "QueueMessage",
    "MessageQueue",
    "InMemoryQueue",
    "SqsQueue",
    "GrievanceConsumer",
    "ConsumerStats",
    "parse_event",
    "Handler",
]
