"""Input validation, rate limiting, and dedup guards (offline)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from guards.cache import TTLCache
from guards.ratelimit import RateLimitMiddleware
from main import app

client = TestClient(app)


# --- input validation at the API entry points ---------------------------

def test_start_junk_input_asks_for_description_no_error():
    r = client.post("/api/intake/session/start", json={"channel": "WEB", "message_id": "g1", "text": "hi"})
    assert r.status_code == 200
    b = r.json()
    assert b["status"] == "NEEDS_INFO"
    assert b["draft_card"]["category_id"] is None   # no LLM/classify ran on junk
    assert b["questions"]                            # asks the user to describe
    assert b["stream_token"]                         # conversation continues


def test_start_accepts_real_complaint():
    r = client.post("/api/intake/session/start", json={
        "channel": "WEB", "message_id": "g2", "text": "Garbage not collected and drain blocked near market"})
    assert r.status_code == 200


def test_analyze_junk_input_asks_for_description():
    r = client.post("/api/intake/agent/analyze", json={"text": "hey"})
    assert r.status_code == 200
    b = r.json()
    assert b["mode"] == "needs_more_info"
    assert b["questions"]


def test_analyze_accepts_and_dedups():
    body = {"text": "Water pipe leaking badly near the bus stand"}
    r1 = client.post("/api/intake/agent/analyze", json=body)
    r2 = client.post("/api/intake/agent/analyze", json=body)  # served from dedup cache
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["category_id"] == r2.json()["category_id"]


# --- rate limiting -------------------------------------------------------

def test_rate_limit_returns_429_over_limit():
    async def ok(request):
        return PlainTextResponse("ok")

    mini = Starlette(routes=[Route("/x", ok)])
    mini.add_middleware(RateLimitMiddleware, limit=2, window=60)
    c = TestClient(mini)
    assert c.get("/x").status_code == 200
    assert c.get("/x").status_code == 200
    r = c.get("/x")
    assert r.status_code == 429
    assert r.json()["error"] == "rate_limited"


def test_rate_limit_can_be_disabled_for_testing(monkeypatch):
    async def ok(request):
        return PlainTextResponse("ok")

    monkeypatch.setenv("RATE_LIMIT_PER_MIN", "0")
    mini = Starlette(routes=[Route("/x", ok)])
    mini.add_middleware(RateLimitMiddleware)
    client = TestClient(mini)
    assert all(client.get("/x").status_code == 200 for _ in range(65))


# --- TTL cache -----------------------------------------------------------

def test_ttl_cache_get_set_and_expiry():
    c = TTLCache(ttl=0.05)
    c.set("k", 123)
    assert c.get("k") == 123
    import time
    time.sleep(0.08)
    assert c.get("k") is None
