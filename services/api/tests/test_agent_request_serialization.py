"""Exercise the real model-request boundary without making network calls."""

import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import BaseModel
from pydantic_core import PydanticSerializationError

from agents import provider


class Verdict(BaseModel):
    ok: bool


def test_model_request_serializes_database_timestamp_and_uuid(monkeypatch):
    seen = []

    class Response:
        def json(self):
            return {
                "model": "synthetic-model",
                "choices": [{"message": {"content": '{"ok":true}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 3},
            }

    def post(prompt, **kwargs):
        seen.append(prompt)
        return Response()

    monkeypatch.setattr(provider, "post_deepseek_chat", post)
    identity = uuid4()
    timestamp = datetime(2026, 12, 29, 3, 30, tzinfo=UTC)
    result, usage = provider.generate(
        "planner",
        "Plan the supplied case",
        {"members": [{"submitted_at": timestamp, "incident_id": identity}]},
        Verdict,
    )
    assert result.ok and usage.input_tokens == 10
    encoded = json.loads(seen[0].split("Case data:\n", 1)[1])
    assert encoded["members"][0] == {
        "submitted_at": "2026-12-29T03:30:00Z",
        "incident_id": str(identity),
    }


def test_model_request_rejects_unknown_objects_before_network(monkeypatch):
    monkeypatch.setattr(
        provider,
        "post_deepseek_chat",
        lambda *a, **k: pytest.fail("Invalid context must not reach provider"),
    )
    with pytest.raises(PydanticSerializationError):
        provider.generate("planner", "Plan", {"unsupported": object()}, Verdict)


def test_agent_timeout_default_and_lease_safe_cap(monkeypatch):
    class Response:
        def json(self):
            return {"choices": [{"message": {"content": '{"ok":true}'}}]}

    seen = []

    def post(*args, **kwargs):
        seen.append(kwargs["timeout"])
        return Response()

    monkeypatch.setattr(provider, "post_deepseek_chat", post)
    monkeypatch.delenv("NIVARAN_PLANNER_TIMEOUT_S", raising=False)
    provider.generate("planner", "Synthetic", {}, Verdict)
    monkeypatch.setenv("NIVARAN_PLANNER_TIMEOUT_S", "1000")
    provider.generate("planner", "Synthetic", {}, Verdict)
    assert seen == [20, 40]
