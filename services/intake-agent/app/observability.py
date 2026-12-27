"""Intake tracing hook. Delegates to the shared, env-gated Langfuse tracer.

Only PII-scrubbed text is ever sent, and free text is withheld for sensitive
cases. Disabled or unconfigured -> no-op returning None.
"""

from __future__ import annotations

from typing import Any

from nivaran_catalog.tracing import record_span, tracing_enabled


def langfuse_enabled() -> bool:
    return tracing_enabled()


def trace_intake(
    draft_id: str, scrubbed_text: str, summary: dict[str, Any], *, sensitive: bool = False
) -> str | None:
    return record_span(
        draft_id,
        "intake.turn",
        input={"has_complaint": bool(scrubbed_text)},
        as_type="agent",
        output=summary,
        sensitive=sensitive,
    )


__all__ = ["langfuse_enabled", "trace_intake"]
