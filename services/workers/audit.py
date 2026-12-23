"""AI_SYSTEM audit emission for the Part 2 pipeline.

Builds :class:`AiSystemAuditPayload` rows (actor=``AI_SYSTEM``, scrubbed text
only, non-PII ``model_meta``) and, when a DB connection is available, inserts
them into ``audit_logs``. DB-gated: with ``conn is None`` it just returns the
payload so callers/tests work offline.

Hard rule: ``scrubbed_input`` and ``model_meta`` must carry ZERO raw PII — only
grievance ids, scores, model names, and policy flags.
"""

from __future__ import annotations

from typing import Any

try:
    from nivaran_contracts import AI_SYSTEM_ACTOR, AiSystemAuditPayload
except Exception:  # pragma: no cover - contracts always installed in this repo
    AI_SYSTEM_ACTOR = "AI_SYSTEM"
    AiSystemAuditPayload = None  # type: ignore[assignment]


def build_audit(
    *,
    action: str,
    grievance_id: str | None = None,
    draft_id: str | None = None,
    scrubbed_input: str | None = None,
    model_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a validated AI_SYSTEM audit payload as a plain dict."""
    meta = dict(model_meta or {})
    if AiSystemAuditPayload is not None:
        payload = AiSystemAuditPayload(
            actor=AI_SYSTEM_ACTOR,
            action=action,
            grievance_id=grievance_id,
            draft_id=draft_id,
            scrubbed_input=scrubbed_input,
            model_meta=meta,
        )
        return payload.model_dump(mode="json")
    return {  # pragma: no cover - fallback only
        "actor": AI_SYSTEM_ACTOR,
        "action": action,
        "grievance_id": grievance_id,
        "draft_id": draft_id,
        "scrubbed_input": scrubbed_input,
        "model_meta": meta,
    }


def emit_audit(conn, payload: dict[str, Any]) -> dict[str, Any]:
    """Insert ``payload`` into ``audit_logs`` when a DB conn is present.

    Returns the payload unchanged so it can also be surfaced to the caller.
    DB-gated: ``conn is None`` -> no write (offline/test path).
    """
    if conn is None:
        return payload
    import json

    conn.execute(
        """
        INSERT INTO audit_logs (actor, action, draft_id, grievance_id, scrubbed_input, model_meta)
        VALUES (%s, %s, %s, %s, %s, %s::jsonb)
        """,
        (
            payload.get("actor", AI_SYSTEM_ACTOR),
            payload["action"],
            payload.get("draft_id"),
            payload.get("grievance_id"),
            payload.get("scrubbed_input"),
            json.dumps(payload.get("model_meta", {})),
        ),
    )
    return payload


__all__ = ["AI_SYSTEM_ACTOR", "build_audit", "emit_audit"]
