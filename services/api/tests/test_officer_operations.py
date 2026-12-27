"""Officer close paths, SLA escalation, dispatch, routing inheritance and exports (offline)."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import app
from routers import officer

ROOT = Path(__file__).resolve().parents[3]
HDR = {"Authorization": "Bearer secret-officer"}
client = TestClient(app)


class _Result:
    def __init__(self, rows=()):
        self.rows = list(rows)

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Conn:
    """Records SQL and answers by substring match, first rule wins."""

    def __init__(self, rules):
        self.rules = rules
        self.calls: list[tuple[str, object]] = []

    def execute(self, sql, params=None):
        text = " ".join(sql.split())
        self.calls.append((text, params))
        for needle, rows in self.rules:
            if needle in text:
                return _Result(rows)
        return _Result()

    def commit(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def matching(self, needle):
        return [(t, p) for t, p in self.calls if needle in t]


def _load(path: str, name: str):
    folder = str((ROOT / path).parent)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def use_conn(monkeypatch):
    monkeypatch.setenv("OFFICER_API_TOKEN", "secret-officer")

    def install(rules):
        conn = _Conn(rules)
        monkeypatch.setattr(officer, "_connect", lambda **_: conn)
        return conn

    return install


def _member(gid, status="IN_REVIEW", disputes=0, **kw):
    return {
        "grievance_id": gid, "status": status, "sensitive": False, "identity_hiding": False,
        "responsible_department_id": "D002", "taluka_id": "T015", "dispute_count": disputes,
        "incident_id": "inc-1", **kw,
    }


def test_incident_close_skips_unproven_and_never_rewrites_closed_members(use_conn):
    conn = use_conn([
        ("JOIN incidents i ON i.incident_id = g.incident_id WHERE i.incident_code", [
            _member("GRV-OPEN"), _member("GRV-NEEDS-PROOF", disputes=2),
            _member("GRV-CLOSED", status="CLOSED"), _member("GRV-SENSITIVE", sensitive=True),
        ]),
        ("COALESCE(kind, 'citizen') = 'resolution_proof'", [{"n": 0}]),
    ])
    r = client.post("/api/officer/incidents/INC-1/close", headers=HDR, json={"resolution_text": "Pipe fixed"})
    assert r.status_code == 200
    assert r.json()["closed"] == ["GRV-OPEN"]
    assert set(r.json()["skipped"]) == {"GRV-NEEDS-PROOF", "GRV-SENSITIVE"}
    updates = conn.matching("UPDATE grievances SET status = 'RESOLVED_PENDING_ACK'")
    assert [p[1] for _, p in updates] == ["GRV-OPEN"]
    assert [p[2] for _, p in conn.matching("officer.incident_close")] == ["GRV-OPEN"]
    assert [p[1] for _, p in conn.matching("UPDATE department_tasks SET status = 'done'")] == ["GRV-OPEN"]


def test_resolve_finishes_open_work_orders_and_refreshes_incident(use_conn):
    conn = use_conn([
        ("SELECT * FROM grievances", [_member("GRV-1")]),
        ("UPDATE department_tasks SET status = 'done'", [{"task_id": "task-9"}]),
    ])
    r = client.post("/api/officer/grievances/GRV-1/resolve", headers=HDR, json={"resolution_text": "Fixed"})
    assert r.status_code == 200
    _, params = conn.matching("officer.resolve")[0]
    assert json.loads(params[-1]) == {"tasks_completed": ["task-9"]}
    assert conn.matching("UPDATE incidents i")


def test_resolve_requires_photo_after_first_dispute_and_rejects_closed(use_conn):
    use_conn([
        ("SELECT * FROM grievances", [_member("GRV-1", disputes=1)]),
        ("COALESCE(kind, 'citizen') = 'resolution_proof'", [{"n": 0}]),
    ])
    body = {"resolution_text": "Fixed"}
    r = client.post("/api/officer/grievances/GRV-1/resolve", headers=HDR, json=body)
    assert r.status_code == 409 and "photo" in r.json()["detail"]
    use_conn([("SELECT * FROM grievances", [_member("GRV-1", status="CLOSED")])])
    assert client.post("/api/officer/grievances/GRV-1/resolve", headers=HDR, json=body).status_code == 409


def test_ai_lane_is_opt_in_on_the_direct_queue(use_conn):
    conn = use_conn([])
    client.get("/api/officer/direct-grievances", headers=HDR)
    client.get("/api/officer/direct-grievances?include_ai=true", headers=HDR)
    first, second = [t for t, _ in conn.matching("FROM grievances g WHERE")]
    assert "routing_lane = 'AI_LANE'" not in first
    assert "OR g.routing_lane = 'AI_LANE'" in second


@pytest.mark.parametrize("dept,known,code", [("D003", [{"ok": 1}], 200), ("D099", [], 422), ("D002", [{"ok": 1}], 409)])
def test_forward_validates_department_and_keeps_work_order_text(use_conn, dept, known, code):
    conn = use_conn([("SELECT * FROM grievances", [_member("GRV-1")]), ("FROM department_directory", known)])
    r = client.post("/api/officer/grievances/GRV-1/reroute-department", headers=HDR,
                    json={"department_id": dept, "reason": "blocked drain"})
    assert r.status_code == code
    tasks = conn.matching("UPDATE department_tasks SET department_id")
    assert bool(tasks) is (code == 200)
    if tasks:
        assert "CONCAT_WS" in tasks[0][0] and "blocked drain" in tasks[0][1][1]


def test_audit_export_is_scoped_and_neutralises_formulas(use_conn):
    conn = use_conn([("FROM audit_logs a", [{
        "created_at": datetime(2026, 12, 26, tzinfo=timezone.utc), "grievance_id": "GRV-1",
        "actor": "=HYPERLINK(1)", "actor_type": "HUMAN_OFFICER", "action": "officer.resolve",
        "reason_code": None, "department_id": "D002", "category_id": "C003", "grievance_status": "CLOSED",
    }])])
    r = client.get("/api/officer/audit-export.csv?days=7", headers=HDR)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "'=HYPERLINK(1)" in r.text
    assert "g.is_historical = FALSE" in conn.calls[0][0]
    assert client.get("/api/officer/audit-export.csv").status_code == 401


def test_audit_log_is_scoped_and_reports_truncation(use_conn):
    event = {
        "created_at": datetime(2026, 12, 26, tzinfo=timezone.utc), "grievance_id": "GRV-1",
        "actor": "routing-worker", "actor_type": "AI_AGENT", "action": "comp3.routed",
        "reason_code": "ELIGIBLE_AUTO", "department_id": "D002", "category_id": "C003",
        "grievance_status": "IN_REVIEW",
    }
    conn = use_conn([("FROM audit_logs a", [event, event])])
    body = client.get("/api/officer/audit-log?limit=1", headers=HDR).json()
    assert len(body["events"]) == 1 and body["truncated"] is True
    assert "g.is_historical = FALSE" in conn.calls[0][0]
    assert client.get("/api/officer/audit-log").status_code == 401


def test_event_stream_signals_change_without_case_data(use_conn, monkeypatch):
    use_conn([])
    versions = iter(["a", "a", "b"])
    monkeypatch.setattr(officer, "_change_version", lambda _p: next(versions, "b"))
    monkeypatch.setenv("OFFICER_EVENTS_POLL_SECONDS", "0.01")
    monkeypatch.setenv("OFFICER_EVENTS_MAX_SECONDS", "0.1")
    r = client.get("/api/officer/events", headers=HDR)
    assert r.headers["content-type"].startswith("text/event-stream")
    assert r.text.count("event: change") == 1
    assert "GRV-" not in r.text
    assert client.get("/api/officer/events").status_code == 401


def test_sla_breach_moves_ai_case_to_human_queue(monkeypatch):
    sla = _load("services/sla-watchdog/worker.py", "sla_watchdog_worker")
    conn = _Conn([("SELECT grievance_id FROM grievances", [("GRV-LATE",)])])
    monkeypatch.setattr(sla, "connect", lambda: conn)
    assert sla.scan_once() == 1
    sql, _ = conn.matching("UPDATE grievances")[0]
    assert "routing_lane = 'HUMAN_QUEUE'" in sql and "human_review = TRUE" in sql
    assert conn.matching("CITIZEN_NOTIFY") and conn.matching("sla.breached")


def test_outbox_delivers_resolution_layer_events_to_the_named_department(monkeypatch):
    worker = _load("services/outbox-dispatcher/worker.py", "outbox_dispatcher_ops")
    conn = _Conn([
        ("FROM outbox_events", [("e1", "DEPT_DISPATCH", "GRV-1", {"department_id": "D003"}, "k1"),
                                ("e2", "CITIZEN_NOTIFY", "GRV-1", {"template": "RESOLVED"}, "k2")]),
        ("FROM grievances", [("D002", False, None)]),
        ("FROM department_directory", [(False,)]),
    ])
    monkeypatch.setattr(worker, "connect", lambda: conn)
    assert worker.dispatch_batch() == 2
    assert {"DEPT_DISPATCH", "CITIZEN_NOTIFY"} <= set(conn.calls[0][1][0])
    assert [p[0] for _, p in conn.matching("FROM department_directory")] == ["D003", "D002"]
    assert all(p[1] == "SANDBOXED" for _, p in conn.matching("outbox.dispatched"))


@pytest.mark.parametrize("own,sibling,expected", [
    (("AI_LANE", "ELIGIBLE_AUTO"), ("AI_LANE", "LOW_CONFIDENCE"), ("AI_LANE", "ELIGIBLE_AUTO")),
    (("AI_LANE", "ELIGIBLE_AUTO"), ("HUMAN_QUEUE", "SLA_BREACH"), ("AI_LANE", "ELIGIBLE_AUTO")),
    (("AI_LANE", "ELIGIBLE_AUTO"), ("HUMAN_QUEUE", "STRUCTURAL_DANGER"), ("HUMAN_QUEUE", "STRUCTURAL_DANGER")),
    (("HUMAN_QUEUE", "LLM_UNAVAILABLE"), ("AI_LANE", "ELIGIBLE_AUTO"), ("HUMAN_QUEUE", "LLM_UNAVAILABLE")),
])
def test_sibling_inheritance_never_leaves_the_human_queue(own, sibling, expected):
    router = _load("services/routing-worker/worker.py", "routing_worker_ops")
    assert router.inherit_sibling_lane(*own, *sibling) == expected


def test_readonly_connection_never_changes_the_pooled_session(monkeypatch):
    import psycopg
    from routers import officer

    class Conn:
        read_only = None
        statements: list = []

        def execute(self, sql, *args):
            self.statements.append(sql)

    conn = Conn()
    monkeypatch.setenv("DATABASE_URL", "postgresql://offline")
    monkeypatch.setattr(psycopg, "connect", lambda *a, **k: conn)
    assert officer._connect(readonly=True) is conn
    assert conn.read_only is True
    assert conn.statements == []


@pytest.mark.parametrize("role, department, protected, expected", [
    ("OFFICER", "D002", False, 403),
    ("OFFICER", "D003", False, 403),
    ("RESOLVING_OFFICER", None, True, 403),
    ("RESOLVING_OFFICER", None, False, 200),
    ("SUPER_ADMIN", None, False, 200),
])
def test_pending_department_assignment_is_central(
    use_conn, role, department, protected, expected,
):
    from guards.officer_auth import OfficerPrincipal, issue_token

    row = _member("GRV-CENTRAL", ext_metadata={"department_assignment_pending": True})
    row["sensitive"] = protected
    conn = use_conn([
        ("SELECT * FROM grievances", [row]),
        ("SELECT 1 FROM department_directory", [{"exists": 1}]),
        ("INSERT INTO department_tasks", [{
            "task_id": "assignment-test", "grievance_id": "GRV-CENTRAL", "department_id": "D003",
            "action_type": "inspection", "status": "pending",
        }]),
    ])
    principal = OfficerPrincipal("test", "test", role, department, None, False)
    response = client.post(
        "/api/officer/grievances/GRV-CENTRAL/dispatch",
        headers={"Authorization": f"Bearer {issue_token(principal)}"},
        json={"department_id": "D003"},
    )
    assert response.status_code == expected, response.text
    assert bool(conn.matching("ext_metadata - 'department_assignment_pending'")) == (expected == 200)


@pytest.mark.parametrize("authorized, verified, expected_lane", [
    (False, False, "HUMAN_QUEUE"),
    (True, True, "AI_LANE"),
])
def test_synthetic_executor_requires_authorization_and_read_back(monkeypatch, authorized, verified, expected_lane):
    from contextlib import nullcontext
    from types import SimpleNamespace
    from unittest.mock import Mock

    worker = _load("services/resolution-worker/worker.py", "test_central_resolution_worker")
    monkeypatch.setenv("DEMO_RESOLUTION_ENABLED", "1")
    solver = Mock()
    solver.check_policy.return_value = SimpleNamespace(needs_human=False)
    conn = _Conn([
        ("SELECT entry_id, approved_phone", [{"entry_id": "demo", "approved_phone": "000"}] if authorized else []),
        ("SELECT public_phone", [{"public_phone": "000"}] if verified else []),
    ])
    conn.transaction = nullcontext
    outcome = worker.resolve_authorized_demo_case(conn, solver, {"grievance_id": "GRV-DEMO"})
    assert outcome["lane"] == expected_lane
    assert outcome["verified"] is verified
    assert solver.request_citizen_confirmation.called is verified


def test_synthetic_executor_with_mismatched_read_back_does_not_request_confirmation(monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace
    from unittest.mock import Mock

    worker = _load("services/resolution-worker/worker.py", "test_central_resolution_worker")
    monkeypatch.setenv("DEMO_RESOLUTION_ENABLED", "1")
    solver = Mock()
    solver.check_policy.return_value = SimpleNamespace(needs_human=False)
    conn = _Conn([
        ("SELECT entry_id, approved_phone", [{"entry_id": "demo", "approved_phone": "000"}]),
        ("SELECT public_phone", [{"public_phone": "999"}]),
    ])
    conn.transaction = nullcontext
    with pytest.raises(RuntimeError, match="read-back"):
        worker.resolve_authorized_demo_case(conn, solver, {"grievance_id": "GRV-DEMO"})
    solver.request_citizen_confirmation.assert_not_called()
    assert not conn.matching("SET applied_at")
