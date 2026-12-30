"""DeepSeek's direct hosted search. Hive credentials stay on the Hive endpoint."""
import os

import httpx
from nivaran_catalog.usage import observe_provider

from gemini import Usage
from research import canonical_url


class DeepSeekSearchError(RuntimeError):
    pass


def generate(prompt, schema):
    key = os.getenv("NIVARAN_NOTICE_DEEPSEEK_API_KEY")
    if not key and (os.getenv("DEEPSEEK_BASE_URL") or "").rstrip("/") in {
        "https://api.deepseek.com", "https://api.deepseek.com/v1",
    }:
        key = os.getenv("DEEPSEEK_API_KEY")
    if not key:
        raise DeepSeekSearchError("A direct DeepSeek API key is required for hosted search")
    model = "deepseek-v4-pro"
    instructions = ("Research with hosted web search. Return only one JSON object, without Markdown, "
                    "matching this schema: ")
    import json
    try:
        result = observe_provider("NOTICE_COLLECTOR", "deepseek", model, lambda: httpx.post(
            "https://api.deepseek.com/v1/responses",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": model, "tools": [{"type": "web_search"}],
                  "input": instructions + json.dumps(schema.model_json_schema()) + "\n" + prompt},
            timeout=httpx.Timeout(80, connect=10),
        ))
    except httpx.HTTPError as error:
        raise DeepSeekSearchError(f"DeepSeek request failed ({type(error).__name__})") from None
    if not result.is_success:
        raise DeepSeekSearchError(f"DeepSeek returned HTTP {result.status_code}")
    data = result.json()
    outputs = data.get("output") or []
    blocks = [part for item in outputs if item.get("type") == "message"
              for part in item.get("content", []) if part.get("type") == "output_text"]
    citations = {
        canonical_url(annotation["url"]) for part in blocks
        for annotation in part.get("annotations", [])
        if annotation.get("type") == "url_citation" and annotation.get("url")
    }
    for item in outputs:
        if item.get("type") == "web_search_call" and item.get("status") == "completed":
            citations.update(canonical_url(source["url"])
                             for source in (item.get("action") or {}).get("sources", []) if source.get("url"))
    text = "".join(part.get("text", "") for part in blocks)
    if not text:
        raise DeepSeekSearchError("DeepSeek returned no structured answer")
    usage = data.get("usage") or {}
    return schema.model_validate_json(text), Usage(
        data.get("model") or model, usage.get("input_tokens", 0), usage.get("output_tokens", 0)
    ), citations
