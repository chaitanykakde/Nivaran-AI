"""Env-gated Langfuse tracing (scrubbed, zero raw PII).

LANGFUSE_ENABLED=1 + keys -> best-effort trace returning a trace_url stored on the
#GRV record. Disabled or unconfigured -> no-op returning None. Only PII-scrubbed
text is ever sent; never raw citizen input, tokens, or identity.
"""

from __future__ import annotations

import os
from typing import Any


def langfuse_enabled() -> bool:
    return os.environ.get("LANGFUSE_ENABLED") == "1"


def trace_intake(draft_id: str, scrubbed_text: str, summary: dict[str, Any]) -> str | None:
    if not langfuse_enabled():
        return None
    pk = os.environ.get("LANGFUSE_PUBLIC_KEY")
    sk = os.environ.get("LANGFUSE_SECRET_KEY")
    if not (pk and sk):
        return None
    try:  # pragma: no cover - requires langfuse + network
        from langfuse import Langfuse

        lf = Langfuse(public_key=pk, secret_key=sk, host=os.environ.get("LANGFUSE_HOST") or None)
        trace = lf.trace(
            name="intake",
            metadata={"draft_id": draft_id},
            input={"scrubbed_text": scrubbed_text},  # already PII-scrubbed
            output=summary,
        )
        get_url = getattr(trace, "get_trace_url", None)
        return get_url() if callable(get_url) else None
    except Exception:
        return None


__all__ = ["langfuse_enabled", "trace_intake"]
