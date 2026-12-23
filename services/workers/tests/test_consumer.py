"""Consumer idempotency + DLQ-redrive semantics (no boto3, in-memory queue)."""

from __future__ import annotations

import pytest
from conftest import make_event

from consumer import GrievanceConsumer, InMemoryQueue


def test_same_event_processed_once_even_if_redelivered():
    queue = InMemoryQueue()
    event = make_event(event_id="evt_fixed_1", grievance_id="GRV-2025-000010")
    # Enqueue the SAME event body twice (simulates an at-least-once redelivery).
    queue.send(event.model_dump_json())
    queue.send(event.model_dump_json())

    calls: list[str] = []
    consumer = GrievanceConsumer(queue, lambda e: calls.append(e.payload.grievance_id))
    consumer.drain()

    assert calls == ["GRV-2025-000010"]  # handler ran exactly once
    assert consumer.stats.processed == 1
    assert consumer.stats.duplicates == 1
    assert consumer.stats.deleted == 2  # both messages removed from the queue
    assert queue.depth == 0


def test_dedupe_by_grievance_id_across_distinct_event_ids():
    queue = InMemoryQueue()
    e1 = make_event(event_id="evt_a", grievance_id="GRV-2025-000011")
    e2 = make_event(event_id="evt_b", grievance_id="GRV-2025-000011")  # same #GRV
    queue.send(e1.model_dump_json())
    queue.send(e2.model_dump_json())

    calls: list[str] = []
    consumer = GrievanceConsumer(queue, lambda e: calls.append(e.event_id))
    consumer.drain()

    assert calls == ["evt_a"]  # second is a duplicate by grievance_id
    assert consumer.stats.duplicates == 1


def test_handler_exception_does_not_delete_and_redrives_to_dlq():
    queue = InMemoryQueue(max_receive_count=3)
    event = make_event(event_id="evt_poison", grievance_id="GRV-2025-000012")
    queue.send(event.model_dump_json())

    def boom(_e):
        raise RuntimeError("downstream failure")

    consumer = GrievanceConsumer(queue, boom)

    # Deliver up to maxReceiveCount; each time the handler fails, the message is
    # NOT deleted, so visibility-timeout expiry returns it to the queue.
    for _ in range(3):
        received = consumer.run_once(wait_time_seconds=0)
        assert received == 1
        queue.requeue_inflight()

    assert consumer.stats.failed == 3
    assert consumer.stats.deleted == 0  # never deleted on failure
    assert len(queue.dlq) == 1  # redriven to the DLQ after maxReceiveCount
    assert queue.depth == 0


def test_idle_sweep_is_a_noop():
    queue = InMemoryQueue()
    calls: list[str] = []
    consumer = GrievanceConsumer(queue, lambda e: calls.append(e.event_id))
    assert consumer.run_once(wait_time_seconds=0) == 0  # no work on empty queue
    assert consumer.stats.processed == 0
    assert calls == []


def test_malformed_body_is_treated_as_failure_not_deletion():
    queue = InMemoryQueue()
    queue.send("{not valid json")
    consumer = GrievanceConsumer(queue, lambda e: None)
    consumer.run_once(wait_time_seconds=0)
    assert consumer.stats.failed == 1
    assert consumer.stats.deleted == 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-q"]))
