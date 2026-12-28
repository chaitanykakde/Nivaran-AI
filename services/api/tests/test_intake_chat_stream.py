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
    body = {"channel":"WEB", "text":"A pipeline is leaking near Shivaji Chowk in Loha taluka.",
            "message_id": str(uuid4()), "language_code":"en"}
    result = client.post("/api/intake/chat/stream", json=body)
    assert result.headers["content-type"].startswith("text/event-stream")
    assert result.headers["x-accel-buffering"] == "no"
    events = frames(result)
    deltas = [event["text"] for name, event in events if name == "delta"]
    assert deltas == ["Please review the location details."]
    name, final = events[-1]
    assert name == "done" and "ui_actions" in final and final["stream_token"]
    assert final.pop("reply_source") == "validated_reply"
    assert "".join(deltas) == final.pop("reply_text")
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


def test_graph_chat_stream_location_and_review_through_submission(monkeypatch):
    from domain.draft_service import DraftService
    from domain.goal_agent import GoalIntakeAgent
    from domain.goal_llm import ScriptedGoalLLM
    from domain.publisher import InMemoryPublisher
    from domain.repository import InMemoryRepository

    def update(patch):
        return {"name": "update_draft", "arguments": patch}

    model = ScriptedGoalLLM([
        {"intent": "NEW_GRIEVANCE", "tool_calls": [
            update({"primary_category_id": "C003", "nearby_landmark": "Shivaji Chowk"}),
            {"name": "request_supporting_images", "arguments": {}},
        ]},
        {"intent": "NEW_GRIEVANCE", "citizen_message": "Tap Skip.", "side_answer": "The department reviews the report once submitted."},
        {"intent": "NEW_GRIEVANCE", "tool_calls": [update({"taluka_id": "T015"})]},
        {"intent": "NEW_GRIEVANCE", "citizen_message": "Review now."},
    ])
    repo = InMemoryRepository()
    service = DraftService(repo, InMemoryPublisher(), intake_agent=GoalIntakeAgent(repo, model))
    monkeypatch.setattr(intake, "get_repo", lambda: repo)
    monkeypatch.setattr(intake, "get_service", lambda: service)
    client = TestClient(app)

    def stream(text, *, expect_progress=True, **context):
        response = client.post("/api/intake/chat/stream", json={
            "text": text, "message_id": str(uuid4()), **context,
        }, params=params)
        events = frames(response)
        if expect_progress:
            stages = [frame["stage"] for event, frame in events if event == "progress"]
            assert "reading" in stages and "preparing" in stages
        name, final = events[-1]
        assert name == "done", final
        assert "".join(frame["text"] for event, frame in events if event == "delta") == final["citizen_message"]
        return final

    params = {}
    opened = stream("Water pipe leaking near Shivaji Chowk, will someone come?", channel="WEB")
    assert [action["type"] for action in opened["ui_actions"]] == ["REQUEST_LOCATION"]
    assert "Skip" not in opened["reply_text"]
    assert opened["reply_text"].startswith("The department reviews the report once submitted.")
    params["stream_token"] = opened["stream_token"]
    draft_id = opened["draft_id"]

    # Resuming an open draft returns its state without mutating it.
    resumed = client.get(f"/api/intake/session/{draft_id}", params=params)
    assert resumed.is_success
    assert resumed.headers["cache-control"] == "no-store"
    assert resumed.json()["draft_id"] == draft_id
    assert resumed.json()["draft_card"]["nearby_landmark"] == "Shivaji Chowk"

    commit = f"/api/intake/session/{draft_id}/confirm"
    assert client.post(commit, params=params).status_code == 409
    mapped = stream("Nanded taluka", draft_id=draft_id)
    assert [action["type"] for action in mapped["ui_actions"]] == ["REQUEST_IMAGES"]
    reviewed = stream("Skip", expect_progress=False, draft_id=draft_id)
    assert reviewed["status"] == "AWAITING_CONFIRM"
    response = client.post(commit, params=params)
    assert response.is_success
    # Closed draft cannot be resumed (token is revoked on submit -> 401, expired -> 410).
    assert client.get(f"/api/intake/session/{draft_id}", params=params).status_code in (401, 410)
    case = repo.get_grievance(response.json()["grievance_id"])
    assert case.taluka_id == "T015"
    assert case.nearby_landmark == "Shivaji Chowk"


def test_place_match_cross_script_and_inflections():
    from domain.place_match import place_was_said

    assert place_was_said("Shivaji Chowk", "शिवाजी चौकाजवळ पाइप फुटला")
    assert place_was_said("Civil Hospital", "सिव्हिल हॉस्पिटलच्या समोर कचरा")
    assert place_was_said("Hadgaon bus stand", "हदगाव बस स्टॅंडवर")
    assert place_was_said("Ward 4", "वार्ड ४ मध्ये")
    assert not place_was_said("Gandhi Chowk", "शिवाजी चौकाजवळ")
    assert not place_was_said("Rampur", "Rampuri road")
    assert not place_was_said("Ward 5", "वार्ड ४ मध्ये")


def test_reply_idempotency_and_topic_replacement(monkeypatch):
    from domain.draft_service import DraftService
    from domain.goal_agent import GoalIntakeAgent
    from domain.goal_llm import ScriptedGoalLLM
    from domain.publisher import InMemoryPublisher
    from domain.repository import InMemoryRepository

    model = ScriptedGoalLLM([
        {"intent": "NEW_GRIEVANCE", "tool_calls": [
            {"name": "update_draft", "arguments": {"primary_category_id": "C003", "taluka_id": "T015", "nearby_landmark": "Shivaji Chowk"}},
        ]},
        {"intent": "NEW_GRIEVANCE", "citizen_message": "Add photos?"},
        {"intent": "NEW_GRIEVANCE", "tool_calls": [
            {"name": "update_draft", "arguments": {"primary_category_id": "C007", "replaces_previous_issue": True, "same_place": False}},
        ]},
        {"intent": "NEW_GRIEVANCE", "citizen_message": "Where is the garbage?"},
    ])
    repo = InMemoryRepository()
    service = DraftService(repo, InMemoryPublisher(), intake_agent=GoalIntakeAgent(repo, model))
    monkeypatch.setattr(intake, "get_repo", lambda: repo)
    monkeypatch.setattr(intake, "get_service", lambda: service)
    client = TestClient(app)

    started = client.post("/api/intake/session/start", json={
        "channel": "WEB", "text": "Water leak near Shivaji Chowk, Nanded", "message_id": str(uuid4()),
    }).json()
    params = {"stream_token": started["stream_token"]}
    did = started["draft_id"]

    mid = str(uuid4())
    r1 = client.post(f"/api/intake/session/{did}/reply", params=params, json={
        "message_id": mid, "text": "Actually no water leak, garbage is piled up instead",
    })
    assert r1.is_success
    assert r1.json()["draft_card"]["category_id"] == "C007"
    assert r1.json()["draft_card"]["nearby_landmark"] is None
    assert r1.json()["draft_card"]["broad_location_taluka"] == "Nanded"

    # Retrying the same message_id returns the saved state without invoking the model again.
    r2 = client.post(f"/api/intake/session/{did}/reply", params=params, json={
        "message_id": mid, "text": "Actually no water leak, garbage is piled up instead",
    })
    assert r2.is_success
    assert r2.json()["draft_card"]["category_id"] == "C007"
