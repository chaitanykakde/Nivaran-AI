"""SQS ``grievance.submitted`` publisher contract (Part 1 -> Part 2 handoff).

Part 1 ships the publisher interface and an in-memory implementation used for
local/offline runs and tests. The real SQS-backed publisher (boto3) is deferred.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod

from nivaran_contracts import GrievanceSubmittedEvent, GrievanceSubmittedPayload

from .records import GrievanceRecord


def submission_event(grievance: GrievanceRecord) -> GrievanceSubmittedEvent:
    return GrievanceSubmittedEvent(
        payload=GrievanceSubmittedPayload(
            grievance_id=grievance.grievance_id,
            draft_id=grievance.draft_id,
            category_id=grievance.category_id,
            department_id=grievance.responsible_department_id,
            broad_location_taluka=grievance.broad_location_taluka,
            priority=grievance.priority,
            sensitive=grievance.sensitive,
            identity_hiding=grievance.identity_hiding,
            policy_version=(grievance.ext_metadata or {}).get("policy_version"),
        )
    )


class Publisher(ABC):
    @abstractmethod
    def publish(self, event: GrievanceSubmittedEvent) -> str:
        """Publish an event; return the broker message id (or local id)."""


class InMemoryPublisher(Publisher):
    """Captures published events in-process (default for Part 1 local/tests)."""

    def __init__(self) -> None:
        self.published: list[GrievanceSubmittedEvent] = []

    def publish(self, event: GrievanceSubmittedEvent) -> str:
        self.published.append(event)
        return event.event_id

    def last(self) -> GrievanceSubmittedEvent | None:
        return self.published[-1] if self.published else None


class SqsPublisher(Publisher):
    """Real AWS SQS publisher for ``grievance.submitted``.

    ``client`` is injectable so unit tests pass a fake (no boto3/network). In
    production it lazily builds ``boto3.client('sqs')``. The DLQ is handled by the
    queue's own redrive policy (maxReceiveCount), so publish just sends the body.
    """

    def __init__(self, queue_url: str, client=None, region: str | None = None) -> None:
        self._queue_url = queue_url
        self._client = client
        self._region = region or os.environ.get("AWS_REGION", "ap-south-1")

    def _get_client(self):
        if self._client is None:
            import boto3  # lazy; only needed for real sends

            self._client = boto3.client("sqs", region_name=self._region)
        return self._client

    def publish(self, event: GrievanceSubmittedEvent) -> str:
        resp = self._get_client().send_message(
            QueueUrl=self._queue_url,
            MessageBody=event.model_dump_json(),
        )
        return resp.get("MessageId", event.event_id)


def build_default_publisher() -> Publisher:
    """Real SQS when NIVARAN_SQS_URL is set (+ boto3 available), else in-memory."""
    queue_url = os.environ.get("NIVARAN_SQS_URL") or os.environ.get("SQS_GRIEVANCE_SUBMITTED_URL")
    if queue_url:
        try:
            import boto3  # noqa: F401  (presence check)

            return SqsPublisher(queue_url)
        except Exception:
            pass
    return InMemoryPublisher()


__all__ = ["Publisher", "InMemoryPublisher", "SqsPublisher", "build_default_publisher"]
