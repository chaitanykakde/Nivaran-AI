"""JSON-mode LLM adapter for the goal-based Intake Agent."""

from __future__ import annotations

import json
import os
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

    def complete(self, prompt: str) -> dict[str, Any]:
        last: Exception | None = None
        if deepseek_api_keys():
            try:
                resp = post_deepseek_chat(prompt, timeout=self.timeout, json_mode=True, max_tokens=1800)
                return _loads(deepseek_message_text(resp.json()))
            except Exception as exc:  # noqa: BLE001
                last = exc
        if gemini_api_keys():
            try:
                from nivaran_catalog.gemini_failover import post_gemini
                from nivaran_catalog.llm_complete import gemini_interactions_text

                model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
                endpoint = "https://generativelanguage.googleapis.com/v1beta/interactions"
                resp = post_gemini(endpoint, json_body={"model": model, "input": prompt}, timeout=self.timeout)
                resp.raise_for_status()
                self.model = model
                return _loads(gemini_interactions_text(resp.json()))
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
