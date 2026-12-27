"""Env-gated Langfuse tracing shared by the API and every worker.

One grievance = one trace. The trace id is derived from the draft id, so intake,
enrichment, routing and the resolution agent all add spans to the same trace
without passing any state between services.

Uses the Langfuse OpenTelemetry SDK. Protected case payloads are withheld.
"""

from __future__ import annotations

import hashlib
import logging
import os
from functools import lru_cache
from typing import Any

from .pii_scrubber import scrub_text

logger = logging.getLogger("nivaran.tracing")

DEFAULT_HOST = "https://cloud.langfuse.com"
WITHHELD = "[WITHHELD_SENSITIVE]"
_MAX_TEXT = 2000
_DROP_KEYS = frozenset(
    {
        "address", "nearby_landmark", "landmark", "locality", "broad_location_locality",
        "latitude", "longitude", "reverse_geocoded_address", "receipt_token", "stream_token",
        "anon_relay_token", "phone", "email", "name", "citizen_name",
    }
)
_FREE_TEXT_KEYS = frozenset(
    {
        "scrubbed_text", "complaint_text", "clean_summary", "summary", "embedding_text", "query",
        "draft_note", "work_order_notes", "rationale", "citizen_message", "arguments", "result",
    }
)


def _keys() -> tuple[str, str] | None:
    pk = (os.environ.get("LANGFUSE_PUBLIC_KEY") or "").strip()
    sk = (os.environ.get("LANGFUSE_SECRET_KEY") or "").strip()
    return (pk, sk) if pk and sk else None


def tracing_enabled() -> bool:
    return os.environ.get("LANGFUSE_ENABLED") == "1" and _keys() is not None


def _host() -> str:
    return (os.environ.get("LANGFUSE_BASE_URL") or os.environ.get("LANGFUSE_HOST") or DEFAULT_HOST).strip().rstrip("/")


def trace_id_for(ref: str) -> str:
    return hashlib.md5(f"nivaran:{ref}".encode(), usedforsecurity=False).hexdigest()


@lru_cache(maxsize=1)
def _client(public_key: str, secret_key: str, base_url: str):
    from langfuse import Langfuse

    return Langfuse(public_key=public_key, secret_key=secret_key, base_url=base_url, timeout=2)


def trace_url_for(ref: str) -> str | None:
    keys = _keys()
    if not keys or not tracing_enabled():
        return None
    try:
        return _client(*keys, _host()).get_trace_url(trace_id=trace_id_for(ref))
    except Exception:
        logger.warning("Langfuse trace URL unavailable")
        return None


def sanitize(value: Any, *, sensitive: bool = False) -> Any:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            name = str(key)
            if name.lower() in _DROP_KEYS:
                continue
            if sensitive and name.lower() in _FREE_TEXT_KEYS:
                out[name] = WITHHELD
            else:
                out[name] = sanitize(item, sensitive=sensitive)
        return out
    if isinstance(value, (list, tuple, set, frozenset)):
        return [sanitize(item, sensitive=sensitive) for item in value]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return scrub_text(str(value))[:_MAX_TEXT]


def record_span(
    ref: str | None,
    name: str,
    *,
    input: Any = None,  # noqa: A002 - mirrors the Langfuse field name
    output: Any = None,
    metadata: dict[str, Any] | None = None,
    sensitive: bool = False,
    grievance_id: str | None = None,
    as_type: str = "span",
    model: str | None = None,
    usage_details: dict[str, int] | None = None,
) -> str | None:
    """Add one span to the case trace. Returns the trace URL, or None if disabled."""
    keys = _keys()
    if not ref or not keys or not tracing_enabled():
        return None
    try:
        client = _client(*keys, _host())
        trace_id = trace_id_for(ref)
        attributes = {"feature": name.split(".", 1)[0], "protected": sensitive}
        if not sensitive:
            attributes.update(sanitize(metadata or {}))
        if grievance_id:
            attributes["grievance_id"] = grievance_id
        with client.start_as_current_observation(
            trace_context={"trace_id": trace_id},
            name=name,
            as_type=as_type,
            input=WITHHELD if sensitive else sanitize(input),
            output=WITHHELD if sensitive else sanitize(output),
            metadata=attributes,
            model=model,
            usage_details=usage_details,
        ):
            pass
        return trace_url_for(ref)
    except Exception as exc:
        logger.warning("Langfuse observation dropped: %s", type(exc).__name__)
        return None


__all__ = ["record_span", "sanitize", "trace_id_for", "trace_url_for", "tracing_enabled", "WITHHELD"]
