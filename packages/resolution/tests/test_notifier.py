"""AuditNotifier: audit-only, idempotent, PII-guarded."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivaran_resolution.notifier import (
    AuditNotifier,
    NotificationError,
    TICKET_CREATED,
)


def test_audit_only_sends_nothing_returns_none():
    n = AuditNotifier()
    assert n.send("GRV-1", TICKET_CREATED, {"department_id": "D001"}) is None
    assert len(n.records) == 1


def test_idempotent_per_grievance_template_state():
    n = AuditNotifier()
    n.send("GRV-1", TICKET_CREATED, {"department_id": "D001"}, task_state="pending")
    n.send("GRV-1", TICKET_CREATED, {"department_id": "D001"}, task_state="pending")
    assert len(n.records) == 1  # second call deduped


def test_rejects_pii_keys():
    n = AuditNotifier()
    with pytest.raises(NotificationError):
        n.send("GRV-1", TICKET_CREATED, {"phone": "9876543210"})


def test_rejects_unknown_template():
    n = AuditNotifier()
    with pytest.raises(NotificationError):
        n.send("GRV-1", "NOT_A_TEMPLATE", {})


def test_sink_is_called_and_delivery_id_returned():
    seen = []

    def sink(record):
        seen.append(record.idempotency_key)
        return "delivery-123"

    n = AuditNotifier(sink=sink)
    out = n.send("GRV-1", TICKET_CREATED, {"department_id": "D001"})
    assert out == "delivery-123"
    assert seen == ["notify:GRV-1:TICKET_CREATED:-"]
