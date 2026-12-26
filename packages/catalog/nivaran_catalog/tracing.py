"""Env-gated Langfuse tracing shared by the API and every worker.

One grievance = one trace. The trace id is derived from the draft id, so intake,
enrichment, routing and the resolution agent all add spans to the same trace
without passing any state between services.

Uses the public ingestion HTTP API (no SDK dependency). Disabled or unconfigured
means no network call and a ``None`` URL. Every string is PII-scrubbed again
here, exact-location keys are dropped, and callers pass ``sensitive=True`` to
withhold free text for protected cases. Tracing never raises.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import threading
import urllib.request
import uuid
from datetime import datetime, timezone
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
    return (os.environ.get("LANGFUSE_HOST") or DEFAULT_HOST).strip().rstrip("/")


def trace_id_for(ref: str) -> str:
    return hashlib.md5(f"nivaran:{ref}".encode(), usedforsecurity=False).hexdigest()


def trace_url_for(ref: str) -> str:
    return f"{_host()}/trace/{trace_id_for(ref)}"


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


def _post(batch: list[dict[str, Any]]) -> None:
    keys = _keys()
    if keys is None:
        return
    auth = base64.b64encode(f"{keys[0]}:{keys[1]}".encode()).decode()
    req = urllib.request.Request(
        f"{_host()}/api/public/ingestion",
        data=json.dumps({"batch": batch}, ensure_ascii=False, default=str).encode("utf-8"),
        headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
            resp.read()
    except Exception as exc:  # noqa: BLE001 - observability must never break a case
        logger.warning("langfuse ingestion failed: %s", type(exc).__name__)


def _send(batch: list[dict[str, Any]]) -> None:
    # Non-daemon: a one-shot worker still flushes its last span before exiting.
    threading.Thread(target=_post, args=(batch,), name="langfuse-ingest").start()


def record_span(
    ref: str | None,
    name: str,
    *,
    input: Any = None,  # noqa: A002 - mirrors the Langfuse field name
    output: Any = None,
    metadata: dict[str, Any] | None = None,
    sensitive: bool = False,
    grievance_id: str | None = None,
) -> str | None:
    """Add one span to the case trace. Returns the trace URL, or None if disabled."""
    if not ref or not tracing_enabled():
        return None
    try:
        now = datetime.now(timezone.utc).isoformat()
        trace_id = trace_id_for(ref)
        trace_body: dict[str, Any] = {"id": trace_id, "name": "grievance"}
        if grievance_id:
            trace_body["metadata"] = {"grievance_id": grievance_id}
        span_body = {
            "id": uuid.uuid4().hex,
            "traceId": trace_id,
            "name": name,
            "startTime": now,
            "endTime": now,
            "input": sanitize(input, sensitive=sensitive),
            "output": sanitize(output, sensitive=sensitive),
            "metadata": sanitize(metadata or {}, sensitive=sensitive),
        }
        _send(
            [
                {"id": str(uuid.uuid4()), "timestamp": now, "type": "trace-create", "body": trace_body},
                {"id": str(uuid.uuid4()), "timestamp": now, "type": "span-create", "body": span_body},
            ]
        )
        return trace_url_for(ref)
    except Exception as exc:  # noqa: BLE001
        logger.warning("langfuse span dropped: %s", type(exc).__name__)
        return None


__all__ = ["record_span", "sanitize", "trace_id_for", "trace_url_for", "tracing_enabled", "WITHHELD"]
