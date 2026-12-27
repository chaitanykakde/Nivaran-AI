"""Intake service facade.

start_intake / continue_intake / apply_manual_edit / pause_safe_noop.
Zero LLM calls on passive reads (pause_safe_noop) or manual edits. Zero pgvector
embedding calls during Part 1 intake. thread_id = draft_id for checkpointing.
"""

from __future__ import annotations

from typing import Any

from graph import build_graph
from llm_client import LLMClient, build_llm_client
from nodes import build_audit, plan_clarification, policy_gate


class IntakeService:
    def __init__(
        self,
        catalog,
        llm: LLMClient | None = None,
        *,
        max_rounds: int = 3,
        model: str | None = None,
        checkpointer=None,
    ) -> None:
        self.catalog = catalog
        self.llm = llm or build_llm_client()
        self.max_rounds = max_rounds
        self.model = model or getattr(self.llm, "model", "mock")
        self.graph = build_graph(
            catalog, self.llm, max_rounds=max_rounds, model=self.model, checkpointer=checkpointer
        )
        # Per-draft last state (source of truth for continue/edit across turns).
        self._states: dict[str, dict[str, Any]] = {}

    def _config(self, draft_id: str) -> dict:
        return {"configurable": {"thread_id": draft_id}}  # thread_id = draft_id

    def start_intake(
        self,
        draft_id: str,
        channel: str,
        scrubbed_text: str,
        *,
        language_code: str | None = None,
        geo_metadata: dict | None = None,
        photo_refs: list | None = None,
    ) -> dict[str, Any]:
        state = {
            "draft_id": draft_id,
            "channel": channel,
            "language_code": language_code,
            "scrubbed_text": scrubbed_text,
            "geo_metadata": geo_metadata,
            "photo_refs": photo_refs or [],
            "clarification_round": 0,
            "audit_payload": {},
        }
        result = self.graph.invoke(state, self._config(draft_id))
        try:
            from observability import trace_intake

            result["trace_url"] = trace_intake(draft_id, scrubbed_text, {"status": result.get("status")})
        except Exception:
            result["trace_url"] = None
        self._states[draft_id] = result
        return result

    def continue_intake(self, draft_id: str, scrubbed_text: str) -> dict[str, Any]:
        prior = self._states.get(draft_id)
        if prior is None:
            raise KeyError(f"unknown draft_id {draft_id}")
        if prior.get("status") == "SUBMITTED":
            raise ValueError("draft already submitted")
        merged = f"{prior.get('scrubbed_text','')}\n{scrubbed_text}".strip()
        state = {
            **prior,
            "scrubbed_text": merged,
            "clarification_round": int(prior.get("clarification_round", 0)) + 1,
        }
        result = self.graph.invoke(state, self._config(draft_id))
        self._states[draft_id] = result
        return result

    def apply_manual_edit(self, draft_id: str, edits: dict[str, Any]) -> dict[str, Any]:
        """Deterministic re-evaluation after a citizen edit. ZERO LLM calls."""
        prior = self._states.get(draft_id)
        if prior is None:
            raise KeyError(f"unknown draft_id {draft_id}")
        slots = {**prior.get("extracted_slots", {}), **{k: v for k, v in edits.items() if v is not None}}
        state = {**prior, "extracted_slots": slots}
        state.update(policy_gate(state, self.catalog))
        state.update(plan_clarification(state, max_rounds=self.max_rounds))
        state.update(build_audit(state, model=self.model))
        self._states[draft_id] = state
        return state

    def pause_safe_noop(self, draft_id: str) -> dict[str, Any] | None:
        """Passive status read / 24h idle window. ZERO LLM calls, zero embeddings."""
        return self._states.get(draft_id)


__all__ = ["IntakeService"]
