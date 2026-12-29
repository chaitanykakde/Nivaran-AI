"""Agent 1: context, correction, retry and safe handoff. Offline."""
from contextlib import contextmanager
import importlib.util
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
import pytest

from agents.planner import service
from agents.provider import Usage
from nivaran_contracts.agent_tools import PlannerResult

USAGE = Usage("test", 1, 1)
CONTEXT = {"department_ids": ["D002"]}


def dispatch(department="D002", checklist="D002"):
    return PlannerResult.model_validate({
        "plan_summary": "Repair the leak", "confidence": .9, "reason_code": "FIELD_WORK",
        "tool_calls": [{"tool": "open_department_work_order", "department_id": department,
                        "instructions": "Repair the pipe at Shivaji Chowk"}],
        "verification_brief": {"expected_solution": "Leak stopped", "requires_visual_proof": False,
                               "department_checklists": {checklist: [
                                   {"id": "fix", "requirement": "Describe the repair", "evidence_kind": "DOCUMENTED"}]}},
    })


@pytest.mark.parametrize("first", [dispatch("D009", "D009"), dispatch("D002", "D003")])
def test_unusable_plan_is_corrected_once(monkeypatch, first):
    replies, prompts = [first, dispatch()], []
    monkeypatch.setattr(service, "generate", lambda _s, prompt, *_a, **_k: (prompts.append(prompt), (replies.pop(0), USAGE))[1])
    result, _ = service.plan(CONTEXT)
    assert result.tool_calls[0].department_id == "D002"
    assert len(prompts) == 2 and "previous response was rejected" in prompts[1]


def test_second_unusable_plan_is_refused(monkeypatch):
    monkeypatch.setattr(service, "generate", lambda *_a, **_k: (dispatch("D009", "D009"), USAGE))
    with pytest.raises(ValueError):
        service.plan(CONTEXT)


class Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


class FakeDb:
    def __init__(self, incident):
        self.incident = incident

    def execute(self, sql, _params=None):
        if "scrubbed_summary,intake_confidence" in sql:
            return Rows([{
                "scrubbed_summary": "Pipe leaking. Need a concrete spot.", "intake_confidence": "HIGH", "category_id": "C003",
                "responsible_department_id": "D002", "taluka_id": "T015",
                "notice_question": "Pipe leaking. Need a concrete spot.", "notice_blocked": False, "secondary_category_ids": [], "precedent_ids": [], "priority": "HIGH",
                "broad_location_taluka": "Nanded", "broad_location_locality": "Shivaji Chowk, Nanded",
                "address": "GPS pin (19.1, 77.3)", "nearby_landmark": "Shivaji Chowk, call 9876543210", "has_gps_pin": True}])
        if "FROM category_master" in sql:
            return Rows([{"category_id": "C003", "category": "Water", "department_id": "D002", "department_name": "Water Supply"}])
        if "SELECT * FROM incidents" in sql:
            return Rows([self.incident])
        if "disputed_at" in sql:
            return Rows([{"disputed_at": None, "has_before": False}])
        return Rows([])

    @contextmanager
    def transaction(self):
        yield


@pytest.fixture
def worker(monkeypatch):
    path = Path(__file__).resolve().parents[2] / "planner-worker" / "worker.py"
    spec = importlib.util.spec_from_file_location("planner_worker_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    iid = uuid4()
    incident = {"incident_id": iid, "routing_lane": "AI_LANE", "ai_taken_over_at": None, "status": "OPEN",
                "work_round": 1, "workflow_version": 1}
    module.seen = {"finish": [], "handoff": [], "context": None}
    module.job = {"retry_count": 0, "payload": {"incident_id": str(iid), "work_round": 1, "workflow_version": 1}}

    @contextmanager
    def connect():
        yield FakeDb(incident)

    monkeypatch.setattr(module, "connect", connect)
    monkeypatch.setattr(module, "claim", lambda *_a: module.job)
    monkeypatch.setattr(module, "fence", lambda *_a: True)
    monkeypatch.setattr(module, "finish", lambda _db, _job, retry=False: module.seen["finish"].append(retry))
    monkeypatch.setattr(module, "handoff", lambda _db, _iid, reason: module.seen["handoff"].append(reason))
    monkeypatch.setattr(module, "audit", lambda *_a, **_k: None)
    monkeypatch.setattr(module, "generation", lambda *_a, **_k: None)
    return module


def test_planner_receives_the_saved_location(worker, monkeypatch):
    def capture(context, fixture=None):
        worker.seen["context"] = context
        return dispatch(), USAGE

    monkeypatch.setattr(worker, "plan", capture)
    monkeypatch.setattr(worker, "apply_plan", lambda *_a: None)
    assert worker.run_once()
    context = worker.seen["context"]
    location = context["members"][0]["location"]
    assert location["place"] == "Shivaji Chowk, Nanded" and location["address"] is None and location["has_gps_pin"]
    assert "Shivaji Chowk" in location["landmark"]
    assert "9876543210" not in str(context) and "19.1" not in str(context)
    assert context["departments"][0]["department_name"] == "Water Supply"
    assert worker.seen["finish"] == [False] and not worker.seen["handoff"]


@pytest.mark.parametrize(("retries", "retry", "handoffs"), [(0, True, []), (1, True, []), (2, False, ["DEGRADED_PLANNER"])])
def test_model_outage_is_retried_before_handoff(worker, monkeypatch, retries, retry, handoffs):
    def down(*_a, **_k):
        raise RuntimeError("provider timeout")

    worker.job["retry_count"] = retries
    monkeypatch.setattr(worker, "plan", down)
    assert worker.run_once()
    assert worker.seen["finish"] == [retry] and worker.seen["handoff"] == handoffs


def test_dispatch_conflict_goes_to_an_officer(worker, monkeypatch):
    def conflict(*_a):
        raise HTTPException(409, "This incident already has work orders for this review")

    monkeypatch.setattr(worker, "plan", lambda *_a, **_k: (dispatch(), USAGE))
    monkeypatch.setattr(worker, "apply_plan", conflict)
    assert worker.run_once()
    assert worker.seen["handoff"] == ["DEGRADED_PLANNER"] and worker.seen["finish"] == [False]
