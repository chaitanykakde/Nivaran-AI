"""Use the actual isolated stub ASGI app instead of a production HTTP endpoint."""
from datetime import datetime, timezone
from uuid import uuid4

import httpx
import pytest

from vapi_adapter.config import Settings
from vapi_adapter.main import create_app
from vapi_adapter.stub import create_stub_app


def test_stub_is_explicitly_opt_in(monkeypatch):
    monkeypatch.delenv("VAPI_STUB_ONLY", raising=False)
    with pytest.raises(RuntimeError):
        create_stub_app()


@pytest.mark.asyncio
async def test_actual_stub_and_adapter_verify_consent_but_never_submit(monkeypatch):
    monkeypatch.setenv("VAPI_STUB_ONLY", "1")
    stub = create_stub_app()
    now = [1800000000.0]
    secret = "synthetic-test-only-credential-value"
    config = Settings(webhook_secret=secret, assistant_id="stub-assistant", org_id="stub-org")
    app = create_app(config, transport=httpx.ASGITransport(app=stub), clock=lambda: now[0])
    async with app.router.lifespan_context(app):
        now[0] += 1
        call = {"id": str(uuid4()), "assistantId": "stub-assistant", "orgId": "stub-org",
                "type": "inboundPhoneCall", "createdAt": datetime.fromtimestamp(now[0], timezone.utc).isoformat()}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://adapter.test",
                                     headers={"Authorization": "Bearer " + secret}) as client:
            async def tool(name, args=None):
                response = await client.post("/webhooks/vapi", json={"message": {"type": "tool-calls", "call": call,
                    "toolCallList": [{"id": str(uuid4()), "type": "function", "function": {
                        "name": name, "arguments": args or {}}}]}})
                assert response.status_code == 200
                return response.json()["results"][0]

            assert "result" in await tool("nivaran_start", {"text": "Synthetic validation only"})
            assert "result" in await tool("nivaran_edit", {"address": "Synthetic test location"})
            assert "result" in await tool("nivaran_review")
            assert (await tool("nivaran_confirm"))["error"] == "fresh_explicit_caller_confirmation_required"
            now[0] += 1
            response = await client.post("/webhooks/vapi", json={"message": {"type": "transcript", "call": call,
                "role": "user", "transcriptType": "final", "timestamp": now[0] * 1000,
                "transcript": "Yes, submit my grievance"}})
            assert response.status_code == 200
            assert (await tool("nivaran_confirm"))["error"] == "submission_disabled_pending_stub_validation"
            session = app.state.bridge.sessions[call["id"]]
            assert session.receipt_token is None and session.committed is None
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=stub), base_url="http://stub.test") as client:
            response = await client.post(f"/api/intake/session/{session.draft_id}/confirm",
                headers={"Authorization": "Bearer " + session.stream_token})
            assert response.status_code == 409
