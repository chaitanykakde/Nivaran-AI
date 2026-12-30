"""Plain-language view of a case: its stages with times, and why it went where it did.

Used by both the public citizen lookup and the officer console so the two never
disagree. Output carries no identity, officer names or task notes.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

_OPEN_TASK = {"pending", "in_progress", "blocked"}
_AWAITING_CITIZEN = {"RESOLVED", "RESOLVED_PENDING_ACK", "PARTIALLY_RESOLVED"}

#: Why a person handles the case. Unknown codes use a neutral sentence.
HUMAN_REASONS: dict[str, str] = {
    "POLICY_LOCK_SENSITIVE": "it is a sensitive matter that only an officer may decide",
    "POLICY_LOCK_IDENTITY_HIDING": "the citizen's identity must stay protected, so AI may not act on it",
    "MISCONDUCT_ALLEGATION": "it alleges staff misconduct, so it is reviewed independently of that department",
    "AUTO_RESOLUTION_DISALLOWED": "policy does not allow AI to resolve this type of complaint",
    "D020_FALLBACK": "no single department clearly owns it, so an officer must decide who acts",
    "MULTI_DEPT_COORDINATION": "it needs more than one department to work together",
    "UNMAPPED_LOCATION_TRIAGE": "the location could not be matched to a taluka and needs checking",
    "LLM_UNAVAILABLE": "the AI service was unavailable, so it was passed to an officer to avoid delay",
    "LLM_TIMEOUT": "the AI service did not answer in time, so it was passed to an officer to avoid delay",
    "LOW_CONFIDENCE": "the AI was not confident enough to act on it alone",
    "DEGRADED_VECTOR": "similar past cases could not be checked, so AI may not act alone",
    "INCIDENT_POLICY_REVIEW": "one or more complaints in the shared incident require Addressal review",
    "INCIDENT_HUMAN_REVIEW": "the shared incident is already with Addressal",
    "DEGRADED_POLICY": "the policy for this category could not be checked, so AI may not act alone",
    "DISPUTE_REOPEN": "the citizen said the problem was not fixed",
    "PARTIAL_SATISFACTION": "the citizen said the problem was only partly fixed",
    "PROOF_REQUIRED": "the citizen disputed the fix twice, so a completion photo is required",
    "SLA_BREACH": "the deadline passed without a resolution",
    "ESCALATED": "an officer escalated it to a higher authority",
    "HUMAN_CLOSE_REQUIRED": "only an officer may close this case",
}


def _get(item: Any, key: str) -> Any:
    return item.get(key) if isinstance(item, dict) else getattr(item, key, None)


def _value(raw: Any) -> str:
    return str(getattr(raw, "value", raw) or "")


def handled_by(case: Any) -> str | None:
    lane = _get(case, "routing_lane")
    return {"AI_LANE": "AI", "HUMAN_QUEUE": "HUMAN"}.get(lane or "")


def explain(case: Any, *, department: str | None, category: str | None, audit: list[dict] | None = None) -> dict:
    """One line for the department and one for AI versus officer."""
    dept = department or _get(case, "responsible_department_id") or "The department"
    code = _get(case, "routing_reason_code")
    moved = next((a for a in reversed(audit or []) if a.get("action") == "officer.reroute_department"), None)
    if moved:
        dept_code = "FORWARDED"
        dept_line = f"{dept} was assigned because an officer forwarded the case to it."
    elif code == "MISCONDUCT_ALLEGATION":
        dept_code = "INDEPENDENT_REVIEW"
        dept_line = f"{dept} was assigned so the complaint is not reviewed by the department it is about."
    elif code == "MULTI_DEPT_COORDINATION":
        dept_code = "MULTI_DEPT"
        dept_line = f"{dept} was assigned because the problem involves more than one department."
    elif category:
        dept_code = "CATEGORY"
        dept_line = f"{dept} was assigned because it is responsible for “{category}” complaints."
    else:
        dept_code = "CATEGORY"
        dept_line = f"{dept} was assigned from the complaint's category."

    handler = handled_by(case)
    if handler == "AI":
        line = (
            "The AI agent is handling this because it is a routine, non-sensitive complaint that policy allows AI "
            "to manage. It goes to an officer if the citizen disputes the fix or the deadline passes."
        )
    elif handler == "HUMAN":
        line = f"An officer is handling this because {HUMAN_REASONS.get(code or '', 'it needs a human decision')}."
    else:
        line = "The complaint is being checked. AI or an officer will be chosen shortly."
    return {
        "handled_by": handler,
        "reason_code": code,
        "department_reason_code": dept_code,
        "department_reason": dept_line,
        "handling_reason": line,
    }


def build_progress(case: Any, tasks: list[dict], audit: list[dict]) -> dict:
    """Ordered stages for the current round of work.

    A dispute starts a new round, so work done before it no longer counts.
    States: ``done`` (at = finished), ``current`` (at = started), ``pending``.
    """
    status = _value(_get(case, "status"))
    submitted_at = _get(case, "submitted_at")
    closed = status == "CLOSED"
    awaiting = status in _AWAITING_CITIZEN
    finished = closed or awaiting

    def last_at(*actions: str) -> datetime | None:
        times = [a["created_at"] for a in audit if a.get("action") in actions and a.get("created_at")]
        return max(times) if times else None

    disputed_at = last_at("grievance.feedback.dispute", "comp3.dispute_requeue")
    if disputed_at:
        tasks = [
            t for t in tasks
            if t.get("status") in _OPEN_TASK or (t.get("created_at") and t["created_at"] >= disputed_at)
        ]
    orders = [task for task in tasks if task.get("work_order_status")]
    inspections = [t for t in tasks if "inspect" in (t.get("action_type") or "")]
    works = [t for t in tasks if t not in inspections]

    routed_at = last_at("comp3.routed")
    routed = bool(routed_at or _get(case, "routing_lane") or tasks or finished)
    first_task_at = min((t["created_at"] for t in tasks if t.get("created_at")), default=None)

    stages: list[dict] = [{"key": "submitted", "state": "done", "at": submitted_at}]
    stages.append({"key": "assigned", "state": "done" if routed else "current", "at": routed_at})
    if disputed_at:
        stages.append({"key": "reopened", "state": "done", "at": disputed_at})
    review_done = bool(tasks) or finished
    stages.append(
        {
            "key": "ai_review" if handled_by(case) == "AI" else "officer_review",
            "state": "done" if review_done else "current" if routed else "pending",
            "at": first_task_at if review_done else (disputed_at or routed_at),
        }
    )

    def work_stage(key: str, items: list[dict]) -> dict | None:
        open_items = [t for t in items if t.get("status") in _OPEN_TASK]
        if open_items and not finished:
            task = open_items[-1]
            return {
                "key": key,
                "state": "current",
                "at": task.get("updated_at") if task["status"] != "pending" else task.get("created_at"),
                "due_at": task.get("due_at"),
                "detail": {"pending": "scheduled"}.get(task["status"], task["status"]),
            }
        if items:
            return {"key": key, "state": "done", "at": max((t["updated_at"] for t in items if t.get("updated_at")), default=None)}
        return None  # nothing recorded: never claim it happened

    inspection = work_stage("inspection", inspections)
    work = work_stage("work", works)
    if inspection:
        stages.append(inspection)
    if orders:
        statuses = {item["work_order_status"] for item in orders}
        completed_orders = statuses <= {"VERIFIED_PASS", "WORK_COMPLETED", "WAIVED"}
        updated = max(item["updated_at"] for item in orders)
        stages.append({"key": "work", "state": "done" if completed_orders or finished else "current",
                       "at": updated, "detail": "Revision requested by verifier" if "REVISION_REQUESTED" in statuses else None})
        if "PENDING_VERIFICATION" in statuses and not finished:
            stages[-1]["state"] = "done" if statuses <= {"PENDING_VERIFICATION", "VERIFIED_PASS", "WORK_COMPLETED", "WAIVED"} else "current"
            stages.append({"key": "verification", "state": "current" if stages[-1]["state"] == "done" else "pending", "at": updated})
        if completed_orders and not finished:
            stages.append({"key": "addressal_approval", "state": "current", "at": updated})
    elif work:
        stages.append(work)
    elif not finished:
        stages.append({"key": "work", "state": "pending", "at": None})

    resolved_at = _get(case, "resolved_at")
    stages.append(
        {
            "key": "confirmation",
            "state": "done" if closed else "current" if awaiting else "pending",
            "at": resolved_at or last_at("resolution.notify", "officer.resolve") if finished else None,
        }
    )
    stages.append(
        {
            "key": "closed",
            "state": "done" if closed else "pending",
            "at": last_at("grievance.feedback.confirm", "resolution.close", "resolution.auto_close") or resolved_at
            if closed
            else None,
        }
    )
    # Exactly one stage is current, so the headline is never ambiguous.
    current = next((s for s in stages if s["state"] == "current"), stages[-1])
    for stage in stages[stages.index(current) + 1:]:
        if stage["state"] == "current":
            stage.update(state="pending", at=None)
    for stage in stages:
        stage.setdefault("due_at", None)
        stage.setdefault("detail", None)
    return {
        "current_stage": current["key"],
        "stages": stages,
        "expected_by": None if finished else current["due_at"] or _get(case, "sla_due_at"),
        "last_update_at": max((t for t in [
            submitted_at, resolved_at, _get(case, "updated_at"), *(s["at"] for s in stages)
        ] if t), default=None),
    }
