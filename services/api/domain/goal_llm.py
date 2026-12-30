"""JSON-mode LLM adapter for the goal-based Intake Agent."""

from __future__ import annotations

import json
import os
import time
from typing import Any

from nivaran_catalog.deepseek_client import (
    deepseek_api_keys,
    deepseek_message_text,
    post_deepseek_chat,
)
from nivaran_catalog.gemini_failover import gemini_api_keys


class AgentLLMError(RuntimeError):
    pass


def _loads(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:]
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1:
        raise AgentLLMError("model did not return JSON")
    return json.loads(raw[start : end + 1])


class GoalLLM:
    def complete(self, prompt: str) -> dict[str, Any]:
        raise NotImplementedError


class LiveGoalLLM(GoalLLM):
    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout
        self.model = os.environ.get("DEEPSEEK_MODEL") or "deepseek"

    def complete(self, prompt: str, *, trace_ref: str | None = None,
                 request_timeout: float | None = None) -> dict[str, Any]:
        from nivaran_catalog.tracing import record_span, trace_url_for
        from nivaran_catalog.usage import observe_provider, usage_context

        def observed(body, parsed, model):
            usage = body.get("usage") or {}
            counts = {}
            for key, fields in (
                ("input", ("prompt_tokens", "total_input_tokens")),
                ("output", ("completion_tokens", "total_output_tokens")),
                ("total", ("total_tokens",)),
            ):
                for field in fields:
                    value = usage.get(field)
                    if type(value) is int and value >= 0:
                        counts[key] = value
                        break
            record_span(
                trace_ref, "intake.model_response", as_type="generation",
                model=body.get("model") or model, usage_details=counts or None,
                output={"valid_json": True},
            )
            return parsed
        last: Exception | None = None
        budget = min(self.timeout, request_timeout) if request_timeout is not None else self.timeout
        if budget <= 0:
            raise AgentLLMError("intake turn budget exhausted")
        deadline = time.monotonic() + budget
        if deepseek_api_keys():
            try:
                with usage_context(trace_url=trace_url_for(trace_ref) if trace_ref else None):
                    resp = observe_provider("INTAKE", "deepseek", self.model, lambda: post_deepseek_chat(
                        prompt, timeout=budget, json_mode=True, max_tokens=1800,
                    ), run_id=trace_ref)
                body = resp.json()
                return observed(body, _loads(deepseek_message_text(body)), self.model)
            except Exception as exc:  # noqa: BLE001
                last = exc
        remaining = deadline - time.monotonic()
        if gemini_api_keys() and remaining > 0:
            try:
                from nivaran_catalog.gemini_failover import post_gemini
                from nivaran_catalog.llm_complete import gemini_interactions_text

                model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
                endpoint = "https://generativelanguage.googleapis.com/v1beta/interactions"
                with usage_context(trace_url=trace_url_for(trace_ref) if trace_ref else None):
                    resp = observe_provider("INTAKE", "gemini", model, lambda: post_gemini(
                        endpoint, json_body={"model": model, "input": prompt}, timeout=remaining,
                    ), fallback=last is not None, run_id=trace_ref)
                resp.raise_for_status()
                self.model = model
                body = resp.json()
                return observed(body, _loads(gemini_interactions_text(body)), model)
            except Exception as exc:  # noqa: BLE001
                last = exc
        raise AgentLLMError(f"intake LLM unavailable: {last}")


class ScriptedGoalLLM(GoalLLM):
    """Deterministic stand-in used by unit tests and the mock provider."""

    def __init__(self, script: list[dict[str, Any]] | None = None, fail: bool = False) -> None:
        self.script = list(script or [])
        self.fail = fail
        self.calls = 0
        self.model = "mock-goal"

    def complete(self, prompt: str) -> dict[str, Any]:
        self.calls += 1
        if self.fail:
            raise AgentLLMError("simulated timeout")
        if self.script:
            return self.script.pop(0)
        return {"tool_calls": [], "citizen_message": "Please share a little more detail.", "intent": "UNCLEAR_OR_NON_CIVIC"}


def build_goal_llm() -> GoalLLM | None:
    provider = (os.environ.get("LLM_PROVIDER") or "mock").lower()
    if provider in {"mock", "offline", "rules", ""}:
        return None
    return LiveGoalLLM()


__all__ = ["AgentLLMError", "GoalLLM", "LiveGoalLLM", "ScriptedGoalLLM", "build_goal_llm"]
