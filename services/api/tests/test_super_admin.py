"""Super admin write access, case correction, history and grouped activity (offline)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from guards.officer_auth import OfficerPrincipal, issue_token
from main import app
from routers import officer
from test_officer_operations import _Conn

client = TestClient(app)
NOW = datetime(2026, 12, 26, tzinfo=timezone.utc)
CASE = {
    "grievance_id": "GRV-1", "status": "IN_REVIEW", "category_id": "C003", "sensitive": False,
    "identity_hiding": False, "is_historical": False, "responsible_department_id": "D002",
    "address": "Old road", "complaint_text": "Old", "anon_relay_token": None, "incident_id": None,
    "dispute_count": 0,
}


@pytest.fixture
def call(monkeypatch):
    monkeypatch.setenv("OFFICER_JWT_SECRET", "test-secret")
    monkeypatch.delenv("OFFICER_API_TOKEN", raising=False)

    def run(method, path, *, role="SUPER_ADMIN", rules=(), body=None):
        conn = _Conn(list(rules))
        monkeypatch.setattr(officer, "_connect", lambda **_: conn)
        dept = "D002" if role == "OFFICER" else None
        token = issue_token(OfficerPrincipal("u1", "someone", role, dept, None, True))
        r = client.request(method, f"/api/officer{path}", json=body, headers={"Authorization": f"Bearer {token}"})
        return r, conn

    return run


def test_only_the_full_super_admin_can_write(call):
    rules = [("SELECT * FROM grievances", [CASE])]
    body = {"resolution_text": "Fixed"}
    assert call("POST", "/grievances/GRV-1/resolve", rules=rules, body=body)[0].status_code == 200
    r, conn = call("POST", "/grievances/GRV-1/resolve", role="SUPER_ADMIN_READONLY", rules=rules, body=body)
    assert r.status_code == 405 and not conn.calls


def test_edit_scrubs_text_and_audits_field_names_only(call):
    r, conn = call(
        "PATCH", "/grievances/GRV-1", rules=[("SELECT * FROM grievances", [CASE])],
        body={"complaint_text": "Call me on 9876543210 about the leak", "address": "New road", "reason": "Typo"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["updated"] == ["address", "complaint_text", "scrubbed_summary"]
    _, params = conn.matching("UPDATE grievances SET")[0]
    assert "New road" in params and "9876543210" not in str(conn.calls)
    assert "[PHONE]" in str(params)
    assert "New road" not in str(conn.matching("INSERT INTO audit_logs"))


def test_edit_to_a_protected_category_protects_the_case(call):
    r, conn = call(
        "PATCH", "/grievances/GRV-1", rules=[("SELECT * FROM grievances", [CASE])],
        body={"category_id": "C018", "reason": "Wrong category"},
    )
    assert r.status_code == 200, r.text
    sql, params = conn.matching("UPDATE grievances SET")[0]
    assert "MASKED_RELAY" in params and "HUMAN_QUEUE" in params
    assert any(str(p).startswith("ANON-") for p in params)


@pytest.mark.parametrize("role,case,status", [
    ("OFFICER", CASE, 403),
    ("SUPER_ADMIN_READONLY", CASE, 405),
    ("SUPER_ADMIN", {**CASE, "is_historical": True}, 404),
])
def test_edit_is_refused(call, role, case, status):
    r, conn = call("PATCH", "/grievances/GRV-1", role=role, rules=[("SELECT * FROM grievances", [case])],
                   body={"address": "New road", "reason": "Typo"})
    assert r.status_code == status
    assert not conn.matching("UPDATE grievances")


def test_history_lists_closed_cases_and_keeps_officer_scope(call):
    rows = [{"grievance_id": "GRV-1", "submitted_at": NOW, "resolved_at": NOW, "updated_at": NOW}]
    rules = [("COUNT(*) AS n", [{"n": 1}]), ("SELECT g.grievance_id", rows)]
    r, conn = call("GET", "/cases?view=closed&q=50%25", role="OFFICER", rules=rules)
    assert r.status_code == 200 and r.json()["total"] == 1
    sql, params = conn.matching("SELECT g.grievance_id")[0]
    assert "IN ('RESOLVED', 'CLOSED')" in sql and "g.responsible_department_id = %s" in sql
    assert params[0] == "D002" and "%50\\%%" in params


def test_activity_has_one_group_per_incident(call):
    event = {"actor": "AI", "actor_type": "AI_SYSTEM", "reason_code": None, "status": "OPEN",
             "category_id": "C003", "department_id": "D002", "taluka_id": "T001", "created_at": NOW}
    r, _ = call("GET", "/audit-groups", rules=[
        ("GROUP BY 1", [{"key": "INC-1", "incident_code": "INC-1", "last_at": NOW, "ids": ["GRV-1", "GRV-2"], "total": 1}]),
        ("ANY(%s)", [{**event, "grievance_id": g, "action": a}
                     for g, a in (("GRV-1", "a"), ("GRV-1", "b"), ("GRV-2", "a"))]),
    ])
    assert r.json()["total"] == 1
    groups = r.json()["groups"]
    assert len(groups) == 1
    assert [(c["grievance_id"], len(c["events"])) for c in groups[0]["cases"]] == [("GRV-1", 2), ("GRV-2", 1)]
