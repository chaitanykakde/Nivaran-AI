"""Officer/Admin RBAC skeleton tests + dispute-reopen (guest flows intact)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from deps import get_repo
from main import app
from guards.officer_auth import OfficerPrincipal, issue_token
from nivaran_contracts import GrievanceStatus

client = TestClient(app)


def test_officer_endpoint_503_when_unconfigured(monkeypatch):
    monkeypatch.delenv("OFFICER_API_TOKEN", raising=False)
    r = client.get("/api/admin/grievances/GRV-2026-000001")
    assert r.status_code == 503  # RBAC not configured (full JWT is Part 2)


def test_officer_token_enforced_and_reopen_flow(monkeypatch):
    monkeypatch.setenv("OFFICER_API_TOKEN", "secret-officer")

    # missing / wrong token
    assert client.get("/api/admin/grievances/GRV-X").status_code == 401
    assert client.get("/api/admin/grievances/GRV-X",
                      headers={"Authorization": "Bearer nope"}).status_code == 403

    # Create a grievance via the guest flow, dispute it, then officer-reopen.
    s = client.post("/api/intake/session/start", json={
        "channel": "WEB", "message_id": "rbac-1", "text": "garbage dumping problem"}).json()
    did, tok = s["draft_id"], s["stream_token"]
    client.post(f"/api/intake/session/{did}/reply?stream_token={tok}",
                json={"message_id": "rbac-1r", "text": "near the central bus stand, Nanded taluka, Nanded district"})
    commit = client.post(f"/api/intake/session/{did}/confirm?stream_token={tok}").json()
    grv = commit["grievance_id"]
    blocked = client.post(f"/api/grievances/{grv}/feedback",
                          json={"decision": "DISPUTE", "receipt_token": commit["receipt_token"]})
    assert blocked.status_code == 409
    grievance = get_repo().get_grievance(grv)
    grievance.status = GrievanceStatus.RESOLVED
    get_repo().save_grievance(grievance)
    disputed = client.post(f"/api/grievances/{grv}/feedback",
                           json={"decision": "DISPUTE", "receipt_token": commit["receipt_token"]})
    assert disputed.status_code == 200

    hdr = {"Authorization": "Bearer secret-officer"}
    assert client.get(f"/api/admin/grievances/{grv}", headers=hdr).status_code == 403
    assert client.post(f"/api/admin/grievances/{grv}/reopen", headers=hdr).status_code == 403
    resolver_token = issue_token(OfficerPrincipal("resolver-test", "resolver", "RESOLVING_OFFICER", None, None, False))
    hdr = {"Authorization": f"Bearer {resolver_token}"}
    assert client.get(f"/api/admin/grievances/{grv}", headers=hdr).json()["status"] == "DISPUTED"
    reopened = client.post(f"/api/admin/grievances/{grv}/reopen", headers=hdr)
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "IN_REVIEW"


def test_analytics_mutations_are_method_not_allowed(monkeypatch):
    monkeypatch.setenv("OFFICER_API_TOKEN", "secret-officer")
    hdr = {"Authorization": "Bearer secret-officer"}
    assert client.post("/api/officer/analytics", headers=hdr).status_code == 405
    assert client.patch("/api/officer/analytics", headers=hdr).status_code == 405
    assert client.delete("/api/officer/analytics", headers=hdr).status_code == 405
