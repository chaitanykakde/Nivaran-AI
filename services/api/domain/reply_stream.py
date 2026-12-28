"""Relay provider tokens only when they match the finalized citizen reply."""
import json
import os

import httpx

from nivaran_catalog.deepseek_client import deepseek_api_keys, deepseek_chat_url, deepseek_model


def provider_deltas(text):
    keys = deepseek_api_keys()
    if not keys or os.getenv("LLM_PROVIDER", "").lower() in {"mock", "offline", "rules"}:
        return
    body = {
        "model": deepseek_model(),
        "messages": [
            {"role": "system", "content": "Copy the exact reply text supplied by the user. Return plain text only. Do not add or change any characters."},
            {"role": "user", "content": text},
        ],
        "max_tokens": 768,
        "stream": True,
        "temperature": 0,
    }
    url = deepseek_chat_url()
    if "thehive.ai" in url:
        body["reasoning_effort"] = "none"
    else:
        body["thinking"] = {"type": "disabled"}
    with httpx.stream("POST", url, headers={"Authorization": f"Bearer {keys[0]}"},
                      json=body, timeout=httpx.Timeout(12, connect=4)) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data:"):
                continue
            data = line.removeprefix("data:").strip()
            if data == "[DONE]":
                return
            for choice in json.loads(data).get("choices") or []:
                text = choice.get("delta", {}).get("content")
                if isinstance(text, str) and text:
                    yield text
