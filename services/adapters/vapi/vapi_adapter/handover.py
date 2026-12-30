"""Route pre-cutover calls to their original in-memory bridge, never migrate tokens.

The candidate starts before a future cutover. Both CDN origin generations keep
using the legacy bridge until that time; the origin must finish deploying first.
Once deployed, calls created at/after the cutoff use the new bridge. A failure in
the legacy path is never retried through a new session or registered again.
"""

from datetime import datetime
from uuid import UUID

from .bridge import ToolError


def uses_legacy(message, settings, now):
    if settings.legacy_url is None:
        return False
    call = message.get("call") or {}
    try:
        UUID(call["id"])
        created = datetime.fromisoformat(call["createdAt"])
        if created.tzinfo is None:
            raise ValueError
        created = created.timestamp()
    except (ValueError, TypeError, KeyError, AttributeError):
        raise ToolError("invalid_call_context") from None
    if (call.get("assistantId") != settings.assistant_id
            or call.get("orgId") != settings.org_id
            or call.get("type") not in {"inboundPhoneCall", "webCall"}):
        raise ToolError("call_not_allowed")
    if created > now + 5 or now >= created + settings.session_ttl_seconds:
        raise ToolError("call_expired_or_predates_process")
    return created < settings.cutover_at
