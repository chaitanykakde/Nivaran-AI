"""Stages, times and reasons shown to citizens and officers (offline)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from domain.case_view import build_progress, explain

T0 = datetime(2026, 12, 26, 9, 0, tzinfo=timezone.utc)


def at(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


def task(kind: str, status: str, start: int, updated: int | None = None) -> dict:
    return {"action_type": kind, "status": status, "created_at": at(start),
            "updated_at": at(updated or start), "due_at": at(5000)}


def view(case: dict, tasks=(), audit=()) -> tuple[dict, dict]:
    audit = [{"action": a, "created_at": at(m)} for a, m in audit]
    out = build_progress({"submitted_at": T0, **case}, list(tasks), audit)
    assert sum(s["state"] == "current" for s in out["stages"]) <= 1
    return out, {s["key"]: s for s in out["stages"]}


def test_new_case_is_waiting_for_a_department():
    out, stages = view({"status": "SUBMITTED"})
    assert out["current_stage"] == "assigned"
    assert stages["submitted"]["at"] == T0
    assert "inspection" not in stages  # never promise a step nobody ordered


def test_inspection_in_progress_has_times_and_deadline():
    out, stages = view(
        {"status": "WAITING_ON_DEPT", "routing_lane": "AI_LANE"},
        [task("inspection", "in_progress", 5, 60)], [("comp3.routed", 2)],
    )
    assert out["current_stage"] == "inspection"
    assert stages["assigned"]["at"] == at(2)
    assert stages["ai_review"] == {"key": "ai_review", "state": "done", "at": at(5), "due_at": None, "detail": None}
    assert stages["inspection"]["at"] == at(60) and stages["inspection"]["detail"] == "in_progress"
    assert out["expected_by"] == at(5000)
    assert stages["work"]["state"] == "pending"


def test_repair_after_inspection_then_citizen_confirmation():
    tasks = [task("inspection", "done", 5, 30), task("repair", "pending", 40)]
    out, stages = view({"status": "WAITING_ON_DEPT", "routing_lane": "HUMAN_QUEUE"}, tasks)
    assert out["current_stage"] == "work" and stages["inspection"]["state"] == "done"
    tasks[1].update(status="done", updated_at=at(90))
    out, stages = view({"status": "RESOLVED_PENDING_ACK", "routing_lane": "HUMAN_QUEUE"}, tasks, [("resolution.notify", 91)])
    assert out["current_stage"] == "confirmation" and stages["work"]["at"] == at(90)
    assert out["expected_by"] is None


def test_dispute_starts_a_new_round():
    out, stages = view(
        {"status": "IN_REVIEW", "routing_lane": "HUMAN_QUEUE", "routing_reason_code": "DISPUTE_REOPEN"},
        [task("repair", "done", 5, 30)], [("comp3.routed", 2), ("grievance.feedback.dispute", 60)],
    )
    assert out["current_stage"] == "officer_review"
    assert stages["reopened"]["at"] == at(60)
    assert stages["work"]["state"] == "pending"


def test_closed_case_is_complete():
    out, stages = view({"status": "CLOSED", "resolved_at": at(90)}, [], [("grievance.feedback.confirm", 100)])
    assert out["current_stage"] == "closed" and stages["closed"]["at"] == at(100)
    assert all(s["state"] == "done" for s in out["stages"])


@pytest.mark.parametrize("case,who,phrase", [
    ({"routing_lane": "AI_LANE", "routing_reason_code": "ELIGIBLE_AUTO"}, "AI", "routine, non-sensitive"),
    ({"routing_lane": "HUMAN_QUEUE", "routing_reason_code": "LOW_CONFIDENCE"}, "HUMAN", "not confident enough"),
    ({"routing_lane": "HUMAN_QUEUE", "routing_reason_code": "NEW_CODE"}, "HUMAN", "needs a human decision"),
    ({"routing_lane": None}, None, "being checked"),
])
def test_reason_says_who_acts_and_why(case, who, phrase):
    why = explain(case, department="Water Supply Department", category="Pipeline leakage")
    assert why["handled_by"] == who and phrase in why["handling_reason"]
    assert why["department_reason"] == (
        "Water Supply Department was assigned because it is responsible for “Pipeline leakage” complaints."
    )
