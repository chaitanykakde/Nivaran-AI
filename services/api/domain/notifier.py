"""Pluggable citizen Notifier — audit-only default (delivery deferred).

Reset / verify tokens and resolution-layer status updates are routed through this
interface instead of being emailed directly. The default ``AuditNotifier`` records
a PII-free outbox entry and sends nothing; a real channel (email / bot / SMS) is
the team's to build behind the same ``send(...)`` signature. See
docs/CITIZEN_NOTIFICATION_AND_ACCESS.md for the full design.

Secrets rule: the outbox record NEVER contains the raw reset/verify token (it is
redacted). The raw secret is kept only in a transient in-memory handoff slot so a
future channel (or an offline test) can pick it up — it is never logged or
persisted.
"""

from __future__ import annotations

import os
import logging
import sys
from pathlib import Path
from urllib.parse import urlencode
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

# Templates the resolution layer + auth layer emit. Auth adds the first two.
TEMPLATES = frozenset(
    {
        "PASSWORD_RESET",
        "EMAIL_VERIFY",
        "TICKET_CREATED",
        "TASK_UPDATE",
        "SLA_NEAR_BREACH",
        "CONFIRMATION_REQUEST",
        "RESOLVED",
        "REOPENED",
    }
)

# Context keys that must never land in the persisted/logged outbox record.
_SECRET_KEYS = frozenset({"token", "raw_token", "password", "reset_token", "verify_token"})


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class OutboxRecord:
    delivery_id: str
    template: str
    recipient_ref: str  # opaque: citizen_id or grievance_id — never raw PII
    context: dict  # redacted (no secrets)
    created_at: datetime = field(default_factory=_now)


class Notifier:
    def send(self, template: str, *, recipient_ref: str, context: dict | None = None) -> str | None:  # pragma: no cover
        raise NotImplementedError


class AuditNotifier(Notifier):
    """Records a redacted outbox entry; performs no real delivery."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.records: list[OutboxRecord] = []
        # Transient raw-secret handoff: (template, recipient_ref) -> raw token.
        # Not logged, not persisted; a real channel or a test reads it, then it
        # is overwritten by the next send of the same kind.
        self._pending_secret: dict[tuple[str, str], str] = {}

    def send(self, template: str, *, recipient_ref: str, context: dict | None = None) -> str | None:
        if template not in TEMPLATES:
            raise ValueError(f"unknown notification template: {template}")
        context = dict(context or {})
        raw_secret = None
        redacted = {}
        for k, v in context.items():
            if k in _SECRET_KEYS:
                raw_secret = v
                redacted[k] = "[REDACTED]"
            elif k in {"email", "phone", "address"}:
                redacted[k] = "[REDACTED]"
            else:
                redacted[k] = v
        delivery_id = str(uuid.uuid4())
        with self._lock:
            self.records.append(
                OutboxRecord(
                    delivery_id=delivery_id,
                    template=template,
                    recipient_ref=recipient_ref,
                    context=redacted,
                )
            )
            if raw_secret is not None:
                self._pending_secret[(template, recipient_ref)] = raw_secret
        return delivery_id

    # -- test / future-channel handoff ------------------------------------
    def pop_secret(self, template: str, recipient_ref: str) -> str | None:
        """Read (and clear) the last raw secret handed off for this recipient."""
        with self._lock:
            return self._pending_secret.pop((template, recipient_ref), None)

    def peek_secret(self, template: str, recipient_ref: str) -> str | None:
        with self._lock:
            return self._pending_secret.get((template, recipient_ref))


class BrevoAuthNotifier(AuditNotifier):
    """Deliver one-time verification emails; raw secrets never enter persistent records."""
    def send(self, template: str, *, recipient_ref: str, context: dict | None = None):
        delivery_id = super().send(template, recipient_ref=recipient_ref, context=context)
        if template != 'EMAIL_VERIFY':
            return delivery_id
        from .citizen_store import get_citizen_store
        account = get_citizen_store().get_by_id(recipient_ref)
        secret = self.pop_secret(template, recipient_ref)
        if account is None or not secret:
            return delivery_id
        worker_dir = str(Path(__file__).resolve().parents[2] / 'workers')
        if worker_dir not in sys.path:
            sys.path.insert(0, worker_dir)
        from citizen_email import citizen_site, send_email, EmailDeliveryError
        try:
            link = citizen_site() + '/#' + urlencode({'verify_email': secret})
            send_email(recipient=account.email, subject='Verify your Nivaran AI email',
                       text='Confirm your email to receive grievance status updates. Open this link: ' + link +
                            '\n\nIf you did not create an account, ignore this email.', event_id=delivery_id)
        except (EmailDeliveryError, ValueError):
            logging.getLogger('nivaran.email').warning('Verification email failed; use resend verification')
        return delivery_id


_notifier: Notifier | None = None
_lock = threading.Lock()


def get_notifier() -> Notifier:
    global _notifier
    if _notifier is None:
        with _lock:
            if _notifier is None:
                _notifier = BrevoAuthNotifier() if os.getenv("CITIZEN_EMAIL_ENABLED") == "1" else AuditNotifier()
    return _notifier


def reset_notifier_for_tests() -> None:
    global _notifier
    with _lock:
        _notifier = None


__all__ = [
    "TEMPLATES",
    "OutboxRecord",
    "Notifier",
    "AuditNotifier",
    "get_notifier",
    "reset_notifier_for_tests",
]
