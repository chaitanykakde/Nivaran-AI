"""Pluggable citizen notification — channel DEFERRED, interface FIXED.

The resolution layer calls ``notify_citizen`` at well-defined moments. The
default :class:`AuditNotifier` only writes a PII-free audit/outbox record; it
sends nothing. Email / bot / SMS channels are the team's to build behind this
same interface (see docs/CITIZEN_NOTIFICATION_AND_ACCESS.md) — the solver loop
does not change when a real channel is added.

A notification context is **PII-free by construction**: ticket id, department,
SLA/due date, status, next step. Never a raw phone, name, or exact address;
sensitive / identity-hiding cases carry only the masked relay alias (ANON-xxx).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable

# Notification templates (closed set). The channel decides how to render each.
TICKET_CREATED = "TICKET_CREATED"
TASK_UPDATE = "TASK_UPDATE"
SLA_NEAR_BREACH = "SLA_NEAR_BREACH"
CONFIRMATION_REQUEST = "CONFIRMATION_REQUEST"
RESOLVED = "RESOLVED"
REOPENED = "REOPENED"
TEMPLATES: frozenset[str] = frozenset(
    {TICKET_CREATED, TASK_UPDATE, SLA_NEAR_BREACH, CONFIRMATION_REQUEST, RESOLVED, REOPENED}
)

#: Keys that must never appear in a notification context (fail-closed PII guard).
_FORBIDDEN_CONTEXT_KEYS: frozenset[str] = frozenset(
    {"phone", "name", "citizen_name", "address", "exact_address", "email", "aadhaar", "id_number"}
)


class NotificationError(ValueError):
    """Raised when a notification context would leak PII."""


def assert_pii_free(context: dict[str, Any]) -> None:
    bad = sorted(k for k in context if k.lower() in _FORBIDDEN_CONTEXT_KEYS)
    if bad:
        raise NotificationError(f"notification context carries PII keys: {bad}")


@dataclass
class NotificationRecord:
    grievance_id: str
    template: str
    task_state: str | None
    context: dict[str, Any]
    delivery_id: str | None = None

    @property
    def idempotency_key(self) -> str:
        return f"notify:{self.grievance_id}:{self.template}:{self.task_state or '-'}"


class Notifier(ABC):
    """The one call the resolution layer makes to reach a citizen."""

    @abstractmethod
    def send(
        self,
        grievance_id: str,
        template: str,
        context: dict[str, Any],
        *,
        task_state: str | None = None,
    ) -> str | None:
        """Return a delivery_id (channel message handle) or ``None`` for audit-only.

        Must be idempotent per (grievance_id, template, task_state) so retries
        never double-send.
        """


class AuditNotifier(Notifier):
    """Default: records a PII-free notification, sends nothing.

    ``sink`` is an optional callback ``(NotificationRecord) -> str | None`` used
    by the production path to write an outbox/audit row and return a delivery id.
    Offline / tests use the in-memory record list.
    """

    def __init__(self, sink: Callable[[NotificationRecord], str | None] | None = None) -> None:
        self._sink = sink
        self.records: list[NotificationRecord] = []
        self._seen: set[str] = set()

    def send(
        self,
        grievance_id: str,
        template: str,
        context: dict[str, Any],
        *,
        task_state: str | None = None,
    ) -> str | None:
        if template not in TEMPLATES:
            raise NotificationError(f"unknown template: {template!r}")
        context = dict(context or {})
        assert_pii_free(context)
        record = NotificationRecord(
            grievance_id=grievance_id,
            template=template,
            task_state=task_state,
            context=context,
        )
        if record.idempotency_key in self._seen:
            # Idempotent: return the prior (audit-only) result without re-recording.
            for prior in self.records:
                if prior.idempotency_key == record.idempotency_key:
                    return prior.delivery_id
            return None
        self._seen.add(record.idempotency_key)
        if self._sink is not None:
            record.delivery_id = self._sink(record)
        self.records.append(record)
        return record.delivery_id


__all__ = [
    "Notifier",
    "AuditNotifier",
    "NotificationRecord",
    "NotificationError",
    "assert_pii_free",
    "TICKET_CREATED",
    "TASK_UPDATE",
    "SLA_NEAR_BREACH",
    "CONFIRMATION_REQUEST",
    "RESOLVED",
    "REOPENED",
    "TEMPLATES",
]
