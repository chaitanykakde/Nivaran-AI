"""Select a configured vision backend. Callers must exclude protected evidence."""
import base64
import os
import time

from nivaran_catalog.deepseek_client import (
    deepseek_api_keys,
    deepseek_message_text,
    post_deepseek_chat,
)
from nivaran_catalog.usage import observe_provider
from nivaran_catalog.gemini_failover import gemini_api_keys, post_gemini
from nivaran_catalog.llm_complete import gemini_interactions_text


def backend():
    if os.getenv("DEEPSEEK_VISION_MODEL") and deepseek_api_keys():
        return "deepseek", os.environ["DEEPSEEK_VISION_MODEL"]
    if os.getenv("GEMINI_VISION_MODEL") and gemini_api_keys():
        return "gemini", os.environ["GEMINI_VISION_MODEL"]
    return None


def complete_vision(prompt, images, *, timeout, metric_stage=None):
    deadline = time.monotonic() + timeout
    selected = backend()
    if not selected:
        raise RuntimeError("No approved vision model is configured")
    provider, model = selected
    def observed(provider, model, transport):
        return observe_provider(metric_stage, provider, model, transport) if metric_stage else transport()

    if provider == "deepseek":
        try:
            response = observed("deepseek", model, lambda: post_deepseek_chat(
                prompt, model=model, timeout=timeout, max_tokens=2048,
                images=tuple(f"data:{mime};base64," + base64.b64encode(data).decode("ascii") for mime,data in images),
            ))
            payload = response.json()
            usage = payload.get("usage") or {}
            return deepseek_message_text(payload), payload.get("model") or model, usage.get("prompt_tokens"), usage.get("completion_tokens")
        except RuntimeError:
            alternate = os.getenv("GEMINI_VISION_MODEL")
            if not alternate or not gemini_api_keys():
                raise
            model = alternate
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise RuntimeError("Vision request budget exhausted")
    parts = [{"text":prompt}, *[{"inlineData":{"mimeType":mime,"data":base64.b64encode(data).decode("ascii")}}
                                for mime,data in images]]
    response = observed("gemini", model, lambda: post_gemini(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        json_body={"contents":[{"parts":parts}],"generationConfig":{"responseMimeType":"application/json","maxOutputTokens":2048}},
        timeout=remaining,
    ))
    payload = response.json()
    usage = payload.get("usageMetadata") or {}
    output = usage.get("candidatesTokenCount")
    return gemini_interactions_text(payload), model, usage.get("promptTokenCount"), (
        output + usage.get("thoughtsTokenCount",0) if output is not None else None
    )
