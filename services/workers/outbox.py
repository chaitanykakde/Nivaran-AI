"""Sandboxed Safe Outbox.

In Part 1/Part 2 the department directory is seeded with mock contacts
(``is_real_contact = False`` for every row). The Safe Outbox is the single choke
point that guarantees NO real external notification/webhook ever leaves the
system for such departments: any dispatch is recorded as a sandboxed (mock) send
instead. This holds even if a real transport were configured.

Unit-testable: the decision is a pure function of ``is_real_contact``; the
transport is injectable and defaults to a no-op recorder.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable


@dataclass(frozen=True)
class Notification:
    """A would-be outbound notification/webhook (PII-scrubbed)."""

    grievance_id: str
    department_id: str
    channel: str  # e.g. "email", "webhook"
    subject: str
    body: str  # scrubbed summary only; never raw citizen text


@dataclass(frozen=True)
class DispatchResult:
    grievance_id: str
    department_id: str
    channel: str
    sandboxed: bool  # True => blocked from real send, recorded only
    delivered: bool  # True only if a real transport actually ran
    reason: str
    at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def as_meta(self) -> dict:
        return {
            "grievance_id": self.grievance_id,
            "department_id": self.department_id,
            "channel": self.channel,
            "sandboxed": self.sandboxed,
            "delivered": self.delivered,
            "reason": self.reason,
        }


# A transport takes a Notification and performs a real send. In this codebase it
# is never wired to anything live; callers may inject one for integration tests.
Transport = Callable[[Notification], None]


class SafeOutbox:
    """Blocks external sends to mock (``is_real_contact=False``) departments."""

    def __init__(self, transport: Transport | None = None) -> None:
        self._transport = transport
        self.sandboxed_log: list[DispatchResult] = []
        self.delivered_log: list[DispatchResult] = []

    def dispatch(self, notification: Notification, *, is_real_contact: bool) -> DispatchResult:
        """Send ``notification`` iff the department is a real contact.

        When ``is_real_contact`` is ``False`` the send is BLOCKED and recorded as
        sandboxed. When ``True`` and a transport is injected, the transport runs;
        otherwise it is still recorded as a (mock) delivery with no transport.
        """
        if not is_real_contact:
            result = DispatchResult(
                grievance_id=notification.grievance_id,
                department_id=notification.department_id,
                channel=notification.channel,
                sandboxed=True,
                delivered=False,
                reason="is_real_contact=False -> external send blocked (sandboxed)",
            )
            self.sandboxed_log.append(result)
            return result

        delivered = False
        reason = "real contact; no live transport configured (recorded only)"
        if self._transport is not None:
            self._transport(notification)
            delivered = True
            reason = "real contact; dispatched via injected transport"

        result = DispatchResult(
            grievance_id=notification.grievance_id,
            department_id=notification.department_id,
            channel=notification.channel,
            sandboxed=False,
            delivered=delivered,
            reason=reason,
        )
        self.delivered_log.append(result)
        return result


__all__ = ["Notification", "DispatchResult", "Transport", "SafeOutbox"]
