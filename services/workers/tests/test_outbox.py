"""Safe Outbox: mock (is_real_contact=False) departments never get real sends."""

from __future__ import annotations

from outbox import Notification, SafeOutbox


def _note(dept="D001"):
    return Notification(
        grievance_id="GRV-2025-000020",
        department_id=dept,
        channel="webhook",
        subject="triaged",
        body="scrubbed summary",
    )


def test_mock_contact_is_sandboxed():
    outbox = SafeOutbox()
    result = outbox.dispatch(_note(), is_real_contact=False)
    assert result.sandboxed is True
    assert result.delivered is False
    assert len(outbox.sandboxed_log) == 1
    assert outbox.delivered_log == []


def test_real_contact_without_transport_is_recorded_not_delivered():
    outbox = SafeOutbox()
    result = outbox.dispatch(_note(), is_real_contact=True)
    assert result.sandboxed is False
    assert result.delivered is False  # no live transport wired
    assert len(outbox.delivered_log) == 1


def test_real_contact_with_transport_delivers_via_injection():
    sent: list[str] = []
    outbox = SafeOutbox(transport=lambda n: sent.append(n.grievance_id))
    result = outbox.dispatch(_note(), is_real_contact=True)
    assert result.sandboxed is False
    assert result.delivered is True
    assert sent == ["GRV-2025-000020"]


def test_transport_never_runs_for_mock_contact():
    sent: list[str] = []
    outbox = SafeOutbox(transport=lambda n: sent.append(n.grievance_id))
    outbox.dispatch(_note(), is_real_contact=False)
    assert sent == []  # external transport blocked for mock departments
