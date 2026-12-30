"""Offline HTTP tests. No Nivaran, Vapi, AWS, or real grievance writes."""
import asyncio
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from nivaran_contracts import DraftSessionResponse
from vapi_adapter.bridge import CONFIRMATION_PHRASES
from vapi_adapter.config import Settings
from vapi_adapter.main import create_app

AUTH = {"Authorization": "Bearer " + "synthetic-test-only-credential-value"}


class Harness:
    def __init__(self):
        self.now = 1800000000.0
        self.requests = []
        self.failure = None
        self.config = Settings(webhook_secret="synthetic-test-only-credential-value",
                               assistant_id="test-assistant", org_id="test-org", submission_enabled=True)
        self.app = create_app(self.config, transport=httpx.MockTransport(self.backend), clock=lambda: self.now)

    def call(self):
        self.now += 1
        return {"id": str(uuid4()), "assistantId": "test-assistant", "orgId": "test-org",
                "type": "inboundPhoneCall", "createdAt": datetime.fromtimestamp(self.now, timezone.utc).isoformat()}

    def backend(self, request):
        self.requests.append(request)
        if self.failure:
            if self.failure == "timeout":
                raise httpx.ReadTimeout("sensitive-provider-body", request=request)
            if self.failure == "invalid":
                return httpx.Response(200, json={"unexpected": "sensitive-provider-body"})
            return httpx.Response(self.failure, json={"detail": "sensitive-provider-body"})
        if request.url.path.endswith("/confirm"):
            return httpx.Response(200, json={"grievance_id": "GRV-2027-000001", "status": "SUBMITTED",
                "receipt_token": "synthetic-private-receipt", "submitted_at": "2027-01-15T08:00:00Z"})
        draft_id = str(uuid4()) if request.url.path.endswith("/start") else request.url.path.split("/")[-2]
        data = DraftSessionResponse(draft_id=draft_id, status="AWAITING_CONFIRM",
            stream_token="synthetic-private-stream" if request.url.path.endswith("/start") else None,
            draft_card={"category_id": "C006", "scrubbed_summary": "Missed waste pickup",
                        "broad_location_taluka": "Nanded", "broad_location_locality": "Bus stand"}).model_dump(mode="json")
        return httpx.Response(200, json=data)

    def tool(self, client, call, name="nivaran_start", args=None, tool_id=None):
        if args is None:
            args = {"text": "Missed garbage pickup near Nanded bus stand"} if name == "nivaran_start" else {}
        return client.post("/webhooks/vapi", headers=AUTH, json={"message": {"type": "tool-calls", "call": call,
            "toolCallList": [{"id": tool_id or str(uuid4()), "type": "function",
                              "function": {"name": name, "arguments": args}}]}})

    def transcript(self, client, call, text="Yes, submit my grievance", **changes):
        self.now += 1
        message = {"type": "transcript", "call": call, "timestamp": self.now * 1000,
                   "role": "user", "transcriptType": "final", "transcript": text, **changes}
        return client.post("/webhooks/vapi", headers=AUTH, json={"message": message})


@pytest.fixture
def h():
    return Harness()


def result(response):
    assert response.status_code == 200
    return response.json()["results"][0]


def prepare(h, client, call):
    assert "result" in result(h.tool(client, call))
    assert "result" in result(h.tool(client, call, "nivaran_review"))


def test_full_flow_strict_payloads_server_only_tokens_and_artifacts_off(h, caplog):
    with TestClient(h.app) as client:
        call = h.call()
        start = result(h.tool(client, call, args={"text": "Missed garbage pickup; call 9876543210", "language_code": "en"}))
        sent = json.loads(h.requests[0].content)
        assert set(sent) == {"channel", "message_id", "text", "transcript_source", "language_code", "privacy_requested"}
        assert sent["channel"] == "VOICE" and sent["transcript_source"] == "server_stt"
        assert "9876543210" not in sent["text"]
        assert result(h.tool(client, call, "nivaran_reply", {"text": "Yes, submit my grievance"}))["error"] == "use_edit_or_review_and_confirm"
        assert len(h.requests) == 1
        assert "result" in result(h.tool(client, call, "nivaran_edit", {"category_id": "C006", "urgency": "HIGH"}))
        assert "result" in result(h.tool(client, call, "nivaran_review"))
        assert h.transcript(client, call).status_code == 200  # live event; no artifacts required in body
        committed = result(h.tool(client, call, "nivaran_confirm"))
        assert json.loads(committed["result"])["grievance_id"] == "GRV-2027-000001"
        assert h.requests[-1].headers["authorization"] == "Bearer synthetic-private-stream"
        assert not h.requests[-1].content and not h.requests[-1].url.query
        assert "synthetic-private" not in json.dumps([start, committed]) + caplog.text
        assert "9876543210" not in caplog.text
        assert len([r for r in h.requests if r.url.path.endswith("/confirm")]) == 1
        assert result(h.tool(client, call, "nivaran_confirm"))["result"] == committed["result"]
        assert len([r for r in h.requests if r.url.path.endswith("/confirm")]) == 1


@pytest.mark.parametrize("text,changes", [
    ("no", {}), ("maybe later", {}), ("Do not submit my grievance", {}), ("Yes submit my grievance", {"role": "assistant"}),
    ("Yes submit my grievance", {"transcriptType": "partial"}),
    ("Yes submit my grievance", {"isFiltered": True}),
    ("Yes submit my grievance", {"timestamp": None}),
])
def test_no_submission_without_fresh_explicit_final_caller_event(h, text, changes):
    with TestClient(h.app) as client:
        call = h.call()
        prepare(h, client, call)
        h.transcript(client, call, text, **changes)
        assert "confirmation_required" in result(h.tool(client, call, "nivaran_confirm"))["error"]
        assert not any(r.url.path.endswith("/confirm") for r in h.requests)


@pytest.mark.parametrize("phrase", CONFIRMATION_PHRASES)
def test_supported_explicit_phrases(h, phrase):
    with TestClient(h.app) as client:
        call = h.call()
        prepare(h, client, call)
        h.transcript(client, call, phrase)
        assert "result" in result(h.tool(client, call, "nivaran_confirm"))


@pytest.mark.parametrize("phrase", [
    "haan ji haan meri request submit kar do",
    "हाँ जी मेरी शिकायत दर्ज कर दीजिए",
    "yes please go ahead and submit it",
    "ok confirm it",
    "ho kara",
    "हो नोंदवा",
])
def test_natural_multilingual_affirmations_confirm(h, phrase):
    with TestClient(h.app) as client:
        call = h.call()
        prepare(h, client, call)
        h.transcript(client, call, phrase)
        assert "result" in result(h.tool(client, call, "nivaran_confirm"))


@pytest.mark.parametrize("phrase", [
    "yes?",
    "haan nahi ruk jao",
    "no wait wrong address",
    "हाँ गलत है बदल दो",
    "हो पण पत्ता बदला",
    "should I say yes?",
])
def test_negations_questions_and_corrections_never_confirm(h, phrase):
    with TestClient(h.app) as client:
        call = h.call()
        prepare(h, client, call)
        h.transcript(client, call, phrase)
        assert "confirmation_required" in result(h.tool(client, call, "nivaran_confirm"))["error"]


def test_early_consent_correction_negative_and_out_of_order_events(h):
    with TestClient(h.app) as client:
        call = h.call()
        h.tool(client, call)
        h.transcript(client, call)
        h.tool(client, call, "nivaran_review")
        assert "error" in result(h.tool(client, call, "nivaran_confirm"))
        h.transcript(client, call)
        old_yes_at = h.now * 1000
        h.transcript(client, call, "No do not submit")
        h.transcript(client, call, timestamp=old_yes_at)
        assert "error" in result(h.tool(client, call, "nivaran_confirm"))
        h.transcript(client, call)
        h.tool(client, call, "nivaran_edit", {"urgency": "HIGH"})
        assert "error" in result(h.tool(client, call, "nivaran_confirm"))
        h.tool(client, call, "nivaran_review")
        h.transcript(client, call)
        h.now += 121
        assert "error" in result(h.tool(client, call, "nivaran_confirm"))


def test_auth_isolation_no_client_capabilities_and_identity(h):
    with TestClient(h.app) as client:
        a, b = h.call(), h.call()
        assert client.post("/webhooks/vapi", json={}).status_code == 401
        prepare(h, client, a)
        h.transcript(client, b)
        assert "error" in result(h.tool(client, a, "nivaran_confirm"))
        assert "error" in result(h.tool(client, b, "nivaran_reply", {"text": "Nanded"}))
        for args in ({"text": "Issue", "phone": "9876543210"}, {"text": "Issue", "draft_id": str(uuid4())},
                     {"text": "Issue", "stream_token": "injected"}, {"text": "Issue", "email": "x@example.test"},
                     {"text": "Issue", "name": "Example"}):
            assert result(h.tool(client, b, args=args))["error"] == "invalid_tool_arguments"
        assert "error" in result(h.tool(client, a, "nivaran_confirm", {"confirmed": True}))
        for key, value in (("orgId", "another-org"), ("assistantId", "another-assistant"), ("type", "outboundPhoneCall")):
            assert result(h.tool(client, {**a, key: value}))["error"] == "call_not_allowed"
        assert client.post("/webhooks/vapi", headers={**AUTH, "X-Call-Id": b["id"]},
                           json={"message": {"type": "status-update", "call": a}}).status_code == 403


def test_idempotency_conflicts_and_retry_after_submit(h):
    with TestClient(h.app) as client:
        call = h.call()
        first = result(h.tool(client, call, tool_id="retry-start"))
        assert result(h.tool(client, call, tool_id="retry-start")) == first
        assert len(h.requests) == 1
        assert "reused" in result(h.tool(client, call, args={"text": "A different issue"}, tool_id="retry-start"))["error"]
        assert "error" in result(h.tool(client, call))  # new tool ID cannot start a second draft
        h.tool(client, call, "nivaran_review")
        h.transcript(client, call)
        first = result(h.tool(client, call, "nivaran_confirm", tool_id="retry-confirm"))
        assert result(h.tool(client, call, "nivaran_confirm", tool_id="retry-confirm")) == first
        assert len(h.requests) == 2


@pytest.mark.parametrize("failure", ["timeout", "invalid", 500, 302])
def test_ambiguous_confirm_is_never_retried_or_restarted(h, failure, caplog):
    with TestClient(h.app) as client:
        call = h.call()
        prepare(h, client, call)
        h.transcript(client, call)
        h.failure = failure
        first = result(h.tool(client, call, "nivaran_confirm", tool_id="failed-confirm"))
        assert "error" in first
        assert result(h.tool(client, call, "nivaran_confirm", tool_id="failed-confirm")) == first
        assert "outcome_unknown" in result(h.tool(client, call, "nivaran_confirm"))["error"]
        assert "outcome_unknown" in result(h.tool(client, call))["error"]
        assert len(h.requests) == 2
        assert "sensitive-provider-body" not in json.dumps(first) + caplog.text


@pytest.mark.parametrize("status", [401, 404, 409, 422, 429])
def test_backend_rejections_are_redacted_and_clear_consent(h, status):
    with TestClient(h.app) as client:
        call = h.call()
        prepare(h, client, call)
        h.transcript(client, call)
        h.failure = status
        first = result(h.tool(client, call, "nivaran_confirm"))
        assert first["error"] == f"backend_rejected_{status}"
        assert "confirmation_required" in result(h.tool(client, call, "nivaran_confirm"))["error"]


def test_cleanup_idle_end_absolute_and_restart_do_not_resurrect(h):
    with TestClient(h.app) as client:
        a, b, c = h.call(), h.call(), h.call()
        for call in (a, b, c):
            h.tool(client, call)
        h.now += 601
        h.app.state.bridge.sweep()
        assert h.app.state.bridge.sessions[a["id"]].stream_token is None
        assert "error" in result(h.tool(client, a))
        assert client.post("/webhooks/vapi", headers=AUTH, json={"message": {
            "type": "status-update", "call": b, "status": "ended"}}).status_code == 200
        assert h.app.state.bridge.sessions[b["id"]].cache == {}
        assert "error" in result(h.tool(client, b))
        h.now += 1801
        h.app.state.bridge.sweep()
        assert not h.app.state.bridge.sessions
        assert "error" in result(h.tool(client, c))
    # Simulated process restart rejects old calls instead of opening fresh drafts.
    with TestClient(h.app) as client:
        assert "predates_process" in result(h.tool(client, a))["error"]


def test_malformed_payload_size_limits_and_json_string_arguments(h):
    with TestClient(h.app) as client:
        call = h.call()
        assert client.post("/webhooks/vapi", headers=AUTH, json=[]).status_code == 400
        assert client.post("/webhooks/vapi", headers=AUTH, content="not-json").status_code == 415
        assert client.post("/webhooks/vapi?secret=forbidden", headers=AUTH, json={}).status_code == 400
        assert client.post("/webhooks/vapi", headers={**AUTH, "Content-Type": "application/json"},
                           content="x" * 262145).status_code == 413
        assert "result" in result(h.tool(client, call, args=json.dumps({"text": "Missed garbage pickup"})))


def test_template_schemas_are_primitive_and_match_models():
    directory = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("vapi_templates", directory / "generate_templates.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    tools, assistant = module.templates()
    assert tools == json.loads((directory / "tools.example.json").read_text())
    assert assistant == json.loads((directory / "assistant.patch.example.json").read_text())
    assert assistant["serverMessages"] == ["tool-calls", "transcript", "status-update"]
    assert assistant["artifactPlan"]["transcriptPlan"] == {"enabled": False}
    for tool in tools:
        schema = tool["function"]["parameters"]
        assert schema["additionalProperties"] is False
        for value in schema.get("properties", {}).values():
            assert value["type"] in {"string", "boolean", "integer", "number"}
            assert "anyOf" not in value and "$ref" not in value
    start = tools[0]["function"]["parameters"]
    assert start["properties"]["language_code"] == {"type": "string"}
    assert "language_code" not in start["required"]


def test_config_refuses_insecure_nonlocal_origins_and_redacts_env(monkeypatch):
    for origin in ("http://public.example", "https://x.test/path", "https://user:pass@x.test", "https://x.test?key=secret"):
        with pytest.raises(ValueError):
            Settings(webhook_secret="synthetic-test-only-credential-value", assistant_id="a", org_id="o", backend_url=origin)
    monkeypatch.setenv("VAPI_WEBHOOK_SECRET", "too-short-sensitive")
    with pytest.raises(RuntimeError) as error:
        Settings.from_env()
    assert "too-short-sensitive" not in str(error.value)


@pytest.mark.asyncio
async def test_concurrent_same_call_retries_issue_one_backend_write(h):
    async with h.app.router.lifespan_context(h.app):
        call = h.call()
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=h.app), base_url="http://adapter.test") as client:
            payload = {"message": {"type": "tool-calls", "call": call, "toolCallList": [
                {"id": "concurrent", "type": "function", "function": {"name": "nivaran_start",
                "arguments": {"text": "Missed pickup near Nanded bus stand"}}}]}}
            responses = await asyncio.gather(*(client.post("/webhooks/vapi", headers=AUTH, json=payload) for _ in range(5)))
        assert all(r.json() == responses[0].json() for r in responses)
        assert len(h.requests) == 1


def test_submission_disabled_by_default_even_after_valid_consent(h):
    h.config = h.config.model_copy(update={"submission_enabled": False})
    h.app = create_app(h.config, transport=httpx.MockTransport(h.backend), clock=lambda: h.now)
    with TestClient(h.app) as client:
        call = h.call()
        prepare(h, client, call)
        h.transcript(client, call)
        assert result(h.tool(client, call, "nivaran_confirm"))["error"] == "submission_disabled_pending_stub_validation"
        assert not any(r.url.path.endswith("/confirm") for r in h.requests)


def test_dashboard_web_call_uses_same_auth_consent_and_submission_off(h):
    h.config = h.config.model_copy(update={"submission_enabled": False})
    h.app = create_app(h.config, transport=httpx.MockTransport(h.backend), clock=lambda: h.now)
    with TestClient(h.app) as client:
        call = {**h.call(), "type": "webCall"}
        prepare(h, client, call)
        assert result(h.tool(client, call, "nivaran_confirm"))["error"] == "fresh_explicit_caller_confirmation_required"
        h.transcript(client, call)
        assert result(h.tool(client, call, "nivaran_confirm"))["error"] == "submission_disabled_pending_stub_validation"
        assert not any(r.url.path.endswith("/confirm") for r in h.requests)
        assert result(h.tool(client, {**call, "orgId": "foreign-org"}))["error"] == "call_not_allowed"


@pytest.mark.asyncio
async def test_concurrent_confirm_retries_only_submit_once(h):
    async with h.app.router.lifespan_context(h.app):
        call = h.call()
        bridge = h.app.state.bridge
        def message(name, tool_id, args=None):
            return {"type": "tool-calls", "call": call, "toolCallList": [{"id": tool_id, "type": "function",
                "function": {"name": name, "arguments": args or {}}}]}
        await bridge.handle(message("nivaran_start", "start", {"text": "Missed pickup near Nanded bus stand"}))
        await bridge.handle(message("nivaran_review", "review"))
        h.now += 1
        await bridge.handle({"type": "transcript", "call": call, "timestamp": h.now * 1000,
            "role": "user", "transcriptType": "final", "transcript": "Yes submit my grievance"})
        responses = await asyncio.gather(*(bridge.handle(message("nivaran_confirm", f"confirm-{i}")) for i in range(5)))
        assert all("result" in r["results"][0] for r in responses)
        assert sum(r.url.path.endswith("/confirm") for r in h.requests) == 1


def test_ignores_newer_optional_backend_fields_without_exposing_them(h):
    def backend_with_extra_fields(request):
        h.requests.append(request)
        if request.url.path.endswith("/confirm"):
            return httpx.Response(200, json={
                "grievance_id": "GRV-2027-000042",
                "status": "SUBMITTED",
                "receipt_token": "synthetic-private-receipt",
                "submitted_at": "2027-01-15T08:00:00Z",
                "future_confirm_field": "ignored",
            })
        draft_id = str(uuid4()) if request.url.path.endswith("/start") else request.url.path.split("/")[-2]
        data = DraftSessionResponse(
            draft_id=draft_id,
            status="AWAITING_CONFIRM",
            stream_token="synthetic-private-stream" if request.url.path.endswith("/start") else None,
            draft_card={
                "category_id": "C008",
                "scrubbed_summary": "Blocked drainage pipe at Shivaji Chowk",
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "Shivaji Chowk",
            },
        ).model_dump(mode="json")
        data["google_address_suggestion"] = {"formatted_address": "Shivaji Chowk, Nanded"}
        data["receipt"] = {"private": "never-expose"}
        data["draft_card"]["address_from_gps"] = False
        return httpx.Response(200, json=data)

    h.app = create_app(h.config, transport=httpx.MockTransport(backend_with_extra_fields), clock=lambda: h.now)
    with TestClient(h.app) as client:
        call = {**h.call(), "type": "webCall"}
        started = result(h.tool(client, call, args={"text": "Blocked drainage pipe at Nanded Shivaji Chowk"}))
        assert "result" in started
        assert "address_from_gps" not in started["result"]
        assert "google_address_suggestion" not in started["result"]
        assert "never-expose" not in started["result"]
        assert "result" in result(h.tool(client, call, "nivaran_review"))
        h.transcript(client, call)
        confirmed = result(h.tool(client, call, "nivaran_confirm"))
        assert json.loads(confirmed["result"])["grievance_id"] == "GRV-2027-000042"
        assert "future_confirm_field" not in confirmed["result"]


def test_auto_skips_optional_photo_offer_on_voice_calls(h):
    calls_seen = []

    def backend_with_photo_offer(request):
        calls_seen.append(request.url.path)
        if request.url.path.endswith("/start"):
            return httpx.Response(200, json=DraftSessionResponse(
                draft_id=str(uuid4()),
                status="NEEDS_INFO",
                stream_token="synthetic-private-stream",
                missing_required_fields=["supporting_images_offer"],
                questions=["Would you like to attach optional photos?"],
                draft_card={
                    "category_id": "C007",
                    "scrubbed_summary": "Garbage near airport",
                    "broad_location_taluka": "Nanded",
                    "broad_location_locality": "Nanded Airport",
                },
            ).model_dump(mode="json"))
        draft_id = request.url.path.split("/")[-2]
        return httpx.Response(200, json=DraftSessionResponse(
            draft_id=draft_id,
            status="AWAITING_CONFIRM",
            draft_card={
                "category_id": "C007",
                "scrubbed_summary": "Garbage near airport",
                "broad_location_taluka": "Nanded",
                "broad_location_locality": "Nanded Airport",
            },
        ).model_dump(mode="json"))

    h.app = create_app(h.config, transport=httpx.MockTransport(backend_with_photo_offer), clock=lambda: h.now)
    with TestClient(h.app) as client:
        call = {**h.call(), "type": "webCall"}
        started = result(h.tool(client, call, args={"text": "Garbage near Nanded airport", "language_code": "hi"}))
        assert json.loads(started["result"])["status"] == "AWAITING_CONFIRM"
        assert len(calls_seen) == 2
        assert calls_seen[0].endswith("/start")
        assert calls_seen[1].endswith("/reply")
        assert "result" in result(h.tool(client, call, "nivaran_review"))
