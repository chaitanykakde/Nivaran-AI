"""SQS ``grievance.submitted`` publisher contract (Part 1 -> Part 2 handoff).

Part 1 ships the publisher interface and an in-memory implementation used for
local/offline runs and tests. The real SQS-backed publisher (boto3) is deferred.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from nivaran_contracts import GrievanceSubmittedEvent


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
    """Production AWS SQS publisher. Deferred to a later pass (needs boto3)."""

    def __init__(self, queue_url: str | None = None) -> None:
        self._queue_url = queue_url

    def publish(self, event: GrievanceSubmittedEvent) -> str:  # pragma: no cover
        raise NotImplementedError("SQS publisher is deferred to a later pass")


def build_default_publisher() -> Publisher:
    return InMemoryPublisher()


__all__ = ["Publisher", "InMemoryPublisher", "SqsPublisher", "build_default_publisher"]
