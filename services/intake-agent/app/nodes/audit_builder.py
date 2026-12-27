"""Builds the mandatory AI_SYSTEM audit payload (zero raw PII).

Records actor, model, confidence, timestamp and a PII-free reasoning string, plus
the resolved routing/policy summary. The input text is already PII-scrubbed.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

from nivaran_contracts import AI_SYSTEM_ACTOR


def _default_model() -> str:
    provider = os.environ.get("LLM_PROVIDER", "mock").strip().lower()
    if provider in {"deepseek", "openai_compat"}:
        return os.environ.get("DEEPSEEK_MODEL", "deepseek-ai/deepseek-v4.1-flash-1214")
    if provider == "gemini":
        return os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    return "mock"


def build_audit(state: dict[str, Any], *, model: str | None = None) -> dict[str, Any]:
    slots = state.get("extracted_slots", {})
    locks = state.get("policy_locks", {})
    prior = state.get("audit_payload", {})
    payload = {
        "actor": AI_SYSTEM_ACTOR,
        "action": "intake.parsed",
        "model": model or _default_model(),
        "confidence": float(state.get("confidence", 0.0)),
        "reasoning": prior.get("reasoning", ""),  # PII-free, from the LLM node
        "category_id": slots.get("category_id"),
        "department_id": slots.get("responsible_department_id"),
        "privacy_mode": slots.get("privacy_mode"),
        "human_review": locks.get("human_review"),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    return {"audit_payload": payload}


__all__ = ["build_audit"]
