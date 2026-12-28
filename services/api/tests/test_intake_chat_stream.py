import json
from uuid import uuid4

from fastapi.testclient import TestClient

from domain.draft_service import DraftServiceError
from main import app
from routers import intake


def frames(response):
    return [(part.splitlines()[0][7:], json.loads(part.splitlines()[1][6:]))
            for part in response.text.split("\n\n") if part.startswith("event: ")]


def test_chat_stream_preserves_draft_and_replays_fallback(monkeypatch):
    client = TestClient(app)
    start = intake.start_session

    def start_with_reply(req, request):
        return start(req, request).model_copy(update={"citizen_message": "Please review the location details."})

    monkeypatch.setattr(intake, "start_session", start_with_reply)
    monkeypatch.setattr(intake, "provider_deltas", lambda _: (x for x in ["Please ", "review ", "the location details."]))
    body = {"channel":"WEB", "text":"A pipeline is leaking near Shivaji Chowk in Loha taluka.",
            "message_id": str(uuid4()), "language_code":"en"}
    result = client.post("/api/intake/chat/stream", json=body)
    assert result.headers["content-type"].startswith("text/event-stream")
    assert result.headers["x-accel-buffering"] == "no"
    events = frames(result)
    assert len(events) > 2 and all(name == "delta" for name, _ in events[:-1])
    name, final = events[-1]
    assert name == "done" and "ui_actions" in final and final["stream_token"]
    assert final.pop("reply_source") == "provider_tokens"
    assert "".join(event["text"] for _, event in events[:-1]) == final.pop("reply_text")
    assert all("reply_text" not in event["text"] for _, event in events[:-1])
    assert client.post("/api/intake/chat", json=body).json() == final
    old = client.post("/api/intake/session/start",json={**body,"message_id":str(uuid4())})
    assert old.is_success and old.json()["draft_card"]


def test_stream_error_exposes_safe_message(monkeypatch):
    def fail(*args):
        raise DraftServiceError("Draft is unavailable", 404)

    monkeypatch.setattr(intake, "_chat_turn", fail)
    result=TestClient(app).post("/api/intake/chat/stream",json={
        "channel":"WEB","text":"Water leak","message_id":str(uuid4())})
    assert frames(result)==[("error",{"status_code":404,"detail":"Draft is unavailable"})]


def test_stream_discards_provider_text_that_changes_validated_reply(monkeypatch):
    client = TestClient(app)
    start = intake.start_session

    def start_with_reply(req, request):
        return start(req, request).model_copy(update={"citizen_message": "Please review the location."})

    monkeypatch.setattr(intake, "start_session", start_with_reply)
    monkeypatch.setattr(intake, "provider_deltas", lambda _: (x for x in ["Please ", "submit now."]))
    response = client.post("/api/intake/chat/stream", json={
        "channel": "WEB", "text": "A pipe is leaking at Shivaji Chowk in Loha taluka.",
        "message_id": str(uuid4()),
    })
    events = frames(response)
    assert "".join(event["text"] for name, event in events if name == "delta") == "Please review the location."
    assert events[-1][1]["reply_source"] == "validated_reply"
