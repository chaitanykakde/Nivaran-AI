"""DeepSeek JSON adapter shared by the Planner and Completion Judge."""
import json
import os
from dataclasses import dataclass
from typing import Any

from nivaran_catalog.deepseek_client import (
    deepseek_message_text,
    deepseek_model,
    post_deepseek_chat,
)
from nivaran_catalog.usage import observe_provider
from pydantic import BaseModel, TypeAdapter

_CONTEXT_JSON = TypeAdapter(dict[str, Any])


@dataclass(frozen=True)
class Usage:
    model: str
    input_tokens: int | None
    output_tokens: int | None


def generate(stage: str, prompt: str, context: dict, schema: type[BaseModel],
             *, images: tuple[bytes, ...] = (), fixture: dict | None = None) -> tuple[Any, Usage]:
    if images and stage != "judge":
        raise ValueError("Planner requests must be text only")
    if fixture is not None:
        return schema.model_validate(fixture), Usage("fixture", None, None)
    model = os.getenv(f"NIVARAN_{stage.upper()}_MODEL") or deepseek_model()
    request = (
        f"{prompt}\nReturn a JSON object matching this schema:\n"
        f"{json.dumps(schema.model_json_schema(),separators=(',',':'))}\n"
        f"Case data:\n{_CONTEXT_JSON.dump_json(context).decode('utf-8')}"
    )
    # Inference runs outside the transaction. Keep this below the 60s job lease,
    # while allowing ordinary provider responses that exceeded the old 8s limit.
    timeout = min(40.0, max(1.0, float(os.getenv(f"NIVARAN_{stage.upper()}_TIMEOUT_S", "20"))))
    metric_stage = "AGENT_1_PLANNER" if stage == "planner" else "AGENT_2_JUDGE"
    if images:
        from agents.vision import complete_vision

        content, model, input_tokens, output_tokens = complete_vision(
            request, tuple(("image/jpeg",image) for image in images), timeout=timeout, metric_stage=metric_stage,
        )
        return schema.model_validate_json(content), Usage(model,input_tokens,output_tokens)
    response = observe_provider(metric_stage, "deepseek", model, lambda: post_deepseek_chat(
        request, model=model, timeout=timeout, max_tokens=2048,
    ))
    payload = response.json()
    usage = payload.get("usage") or {}
    return schema.model_validate_json(deepseek_message_text(payload)), Usage(
        payload.get("model") or model, usage.get("prompt_tokens"), usage.get("completion_tokens"),
    )
