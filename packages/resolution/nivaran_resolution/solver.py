"""The resolution solver: deterministic tools + the AI solver loop.

AI never does field work. "Solved" = the correct department got a work /
inspection / referral TASK, the action is recorded as ``resolution_text``, the
status moves to RESOLVED/CLOSED, and ``resolution_actor`` is AI_SYSTEM or
HUMAN_OFFICER. The five locked sensitive categories may be FILED by the AI but
only CLOSED by a human.

Every step is a small, testable function (a "tool"). The loop just composes
them. No free-text model output decides policy, routing, or closure — the
catalog, the playbook, and the policy locks do.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from . import notifier as notify
from .notifier import AuditNotifier, Notifier
from .playbook import (
    LOCKED_CATEGORY_IDS,
    PlaybookEntry,
    get_resolution_playbook,
)
from .store import ResolutionStore
from .tasks import (
    ACTOR_AI_SYSTEM,
    ACTOR_HUMAN_OFFICER,
    DepartmentTask,
    FEEDBACK_NOT_SATISFIED,
    FEEDBACK_PARTIALLY,
    FEEDBACK_SATISFIED,
    SOLVER_PATH_AI,
    SOLVER_PATH_HUMAN,
    TASK_DONE,
    TASK_PENDING,
)

LANE_AI = "AI_LANE"
LANE_HUMAN = "HUMAN_QUEUE"


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class PolicyOutcome:
    needs_human: bool
    locked: bool
    reason_code: str
    reasons: tuple[str, ...]
    lane: str


@dataclass
class SolveOutcome:
    grievance_id: str
    solver_path: str
    lane: str
    reason_code: str
    task_id: str | None = None
    duplicates: list[str] = field(default_factory=list)
    precedents: list[str] = field(default_factory=list)
    notified: str | None = None
    human_review: bool = False
    steps: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "grievance_id": self.grievance_id,
            "solver_path": self.solver_path,
            "lane": self.lane,
            "reason_code": self.reason_code,
            "task_id": self.task_id,
            "duplicates": list(self.duplicates),
            "precedents": list(self.precedents),
            "notified": self.notified,
            "human_review": self.human_review,
            "steps": list(self.steps),
        }


class ResolutionSolver:
    """Composes the resolution tools over a :class:`ResolutionStore`."""

    def __init__(
        self,
        store: ResolutionStore,
        *,
        notifier: Notifier | None = None,
        catalog: Any | None = None,
    ) -> None:
        self._store = store
        self._notifier = notifier or AuditNotifier()
        self._catalog = catalog

    @property
    def notifier(self) -> Notifier:
        return self._notifier

    # ------------------------------------------------------------------ tools --
    def check_policy(self, grievance: dict[str, Any]) -> PolicyOutcome:
        """Decide AI vs human. Reuses the shared policy-lock primitive.

        Fail closed: unknown category, sensitive, identity-hiding, dispute, or a
        non-auto-resolvable catalog policy all force the human queue.
        """
        category_id = grievance.get("category_id") or ""
        sensitive = bool(grievance.get("sensitive"))
        identity_hiding = bool(grievance.get("identity_hiding"))
        status = grievance.get("status")
        context_health = grievance.get("context_health")
        department_id = grievance.get("responsible_department_id")

        reasons: list[str] = []
        auto_ok = True
        if self._catalog is not None:
            policy = self._catalog.category(category_id)
            if policy is not None:
                sensitive = sensitive or bool(policy.sensitive)
                identity_hiding = identity_hiding or bool(policy.identity_hiding)
                auto_ok = bool(policy.auto_resolution_allowed)
            else:
                auto_ok = False
                reasons.append("DEGRADED_POLICY")

        try:
            from nivaran_catalog.locks import is_policy_locked

            locked, lock_reasons = is_policy_locked(
                category_id=category_id,
                sensitive=sensitive,
                identity_hiding=identity_hiding,
                auto_resolution_allowed=auto_ok,
                department_id=department_id,
                status=status,
                context_health=context_health,
            )
            reasons.extend(lock_reasons)
        except Exception:
            # Self-contained fallback when the catalog package is not on the path.
            locked = (
                category_id in LOCKED_CATEGORY_IDS
                or sensitive
                or identity_hiding
                or not auto_ok
            )
            if category_id in LOCKED_CATEGORY_IDS:
                reasons.append("POLICY_LOCK_SENSITIVE")
            if sensitive:
                reasons.append("POLICY_LOCK_SENSITIVE")
            if identity_hiding:
                reasons.append("POLICY_LOCK_IDENTITY_HIDING")
            if not auto_ok:
                reasons.append("AUTO_RESOLUTION_DISALLOWED")

        if grievance.get("routing_lane") == LANE_HUMAN:
            locked = True
            reasons.append(grievance.get("routing_reason_code") or "HUMAN_QUEUE_ROUTED")
        if int(grievance.get("dispute_count") or 0) > 0:
            locked = True
            reasons.append("DISPUTE_REOPEN")

        uniq = tuple(dict.fromkeys(reasons))
        reason_code = uniq[0] if uniq else "ELIGIBLE_AUTO"
        return PolicyOutcome(
            needs_human=bool(locked),
            locked=bool(locked),
            reason_code=reason_code,
            reasons=uniq,
            lane=LANE_HUMAN if locked else LANE_AI,
        )

    def get_resolution_playbook(self, category_id: str | None) -> PlaybookEntry | None:
        return get_resolution_playbook(category_id, catalog=self._catalog)

    def search_open_duplicates(self, grievance_id: str) -> list[str]:
        return self._store.search_open_duplicates(grievance_id)

    def link_to_incident(self, grievance_id: str, incident_id: str) -> None:
        self._store.update_grievance(grievance_id, incident_id=incident_id)
        self.write_audit_log(
            "resolution.link_incident",
            grievance_id=grievance_id,
            reason_code="INCIDENT_LINK",
            metadata={"incident_id": incident_id},
        )

    def search_precedents(self, grievance_id: str) -> list[str]:
        return self._store.search_precedents(grievance_id)

    def create_department_task(
        self,
        grievance_id: str,
        *,
        department_id: str,
        action_type: str,
        due_at: datetime | None = None,
        notes: str | None = None,
    ) -> DepartmentTask:
        task = self._store.create_department_task(
            DepartmentTask(
                task_id="",
                grievance_id=grievance_id,
                department_id=department_id,
                action_type=action_type,
                status=TASK_PENDING,
                due_at=due_at,
                notes=notes,
            )
        )
        self._store.update_grievance(grievance_id, department_task_id=task.task_id)
        self.write_audit_log(
            "resolution.create_task",
            grievance_id=grievance_id,
            reason_code="TASK_CREATED",
            metadata={
                "task_id": task.task_id,
                "department_id": department_id,
                "action_type": action_type,
            },
        )
        return task

    def get_task_status(self, task_id: str) -> str | None:
        task = self._store.get_task(task_id)
        return task.status if task else None

    def check_sla(self, grievance: dict[str, Any], *, now: datetime | None = None) -> bool:
        """True when the SLA window has been breached (due_at in the past)."""
        due = grievance.get("sla_due_at")
        if not due:
            return bool(grievance.get("sla_breached"))
        if isinstance(due, str):
            try:
                due = datetime.fromisoformat(due)
            except ValueError:
                return bool(grievance.get("sla_breached"))
        return (now or _now()) >= due

    def notify_citizen(
        self,
        grievance_id: str,
        template: str,
        *,
        task_state: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> str | None:
        """PII-free notification. Sensitive cases carry only the masked relay."""
        grievance = self._store.get_grievance(grievance_id) or {}
        context: dict[str, Any] = {
            "grievance_id": grievance_id,
            "department_id": grievance.get("responsible_department_id"),
            "status": grievance.get("status"),
            "sla_due_at": _iso(grievance.get("sla_due_at")),
        }
        if grievance.get("sensitive") or grievance.get("identity_hiding"):
            context["relay"] = grievance.get("anon_relay_token")
        if extra:
            context.update(extra)
        delivery = self._notifier.send(grievance_id, template, context, task_state=task_state)
        self.write_audit_log(
            "resolution.notify",
            grievance_id=grievance_id,
            reason_code=template,
            metadata={"template": template, "task_state": task_state, "delivery_id": delivery},
        )
        return delivery

    def request_citizen_confirmation(self, grievance_id: str) -> str | None:
        grievance = self._store.get_grievance(grievance_id)
        if grievance is None or grievance.get("status") == "CLOSED":
            return None
        self._store.update_grievance(
            grievance_id, status="RESOLVED_PENDING_ACK",
            resolved_at=grievance.get("resolved_at") or _now(),
        )
        return self.notify_citizen(
            grievance_id, notify.CONFIRMATION_REQUEST, task_state=TASK_DONE
        )

    def close_ticket(
        self,
        grievance_id: str,
        *,
        actor: str,
        ai_auto_closed: bool = False,
        resolution_text: str | None = None,
    ) -> dict[str, Any]:
        if actor not in (ACTOR_AI_SYSTEM, ACTOR_HUMAN_OFFICER):
            raise ValueError(f"invalid resolution_actor: {actor!r}")
        grievance = self._store.get_grievance(grievance_id)
        if grievance is None:
            raise KeyError(grievance_id)
        # Hard guard: AI may never close a locked / sensitive grievance.
        if actor == ACTOR_AI_SYSTEM:
            entry = self.get_resolution_playbook(grievance.get("category_id"))
            locked = (
                grievance.get("sensitive")
                or grievance.get("identity_hiding")
                or grievance.get("routing_lane") == LANE_HUMAN
                or (grievance.get("category_id") in LOCKED_CATEGORY_IDS)
                or (entry is not None and not entry.ai_closeable)
            )
            if locked:
                raise PermissionError("AI cannot close a locked/sensitive grievance")
            if grievance.get("citizen_feedback") != FEEDBACK_SATISFIED:
                raise PermissionError("AI cannot close a case without citizen confirmation")
        text = resolution_text or grievance.get("resolution_text")
        self._store.update_grievance(
            grievance_id,
            status="CLOSED",
            resolution_actor=actor,
            ai_auto_closed=bool(ai_auto_closed),
            resolution_text=text,
            resolved_at=_now(),
        )
        self.write_audit_log(
            "resolution.close",
            grievance_id=grievance_id,
            actor=actor,
            actor_type=actor,
            reason_code="AI_AUTO_CLOSE" if ai_auto_closed else "CLOSE",
            metadata={"ai_auto_closed": bool(ai_auto_closed)},
        )
        self.notify_citizen(grievance_id, notify.RESOLVED)
        return self._store.get_grievance(grievance_id) or {}

    def reopen_on_dispute(self, grievance_id: str) -> dict[str, Any]:
        self._store.update_grievance(
            grievance_id,
            status="DISPUTED",
            routing_lane=LANE_HUMAN,
            routing_reason_code="DISPUTE_REOPEN",
            solver_path=SOLVER_PATH_HUMAN,
            human_review=True,
            citizen_feedback=FEEDBACK_NOT_SATISFIED,
        )
        self.write_audit_log(
            "resolution.dispute_reopen",
            grievance_id=grievance_id,
            reason_code="DISPUTE_REOPEN",
        )
        self.notify_citizen(grievance_id, notify.REOPENED)
        return self._store.get_grievance(grievance_id) or {}

    def send_to_human_review(self, grievance_id: str, *, reason_code: str) -> None:
        self._store.update_grievance(
            grievance_id,
            routing_lane=LANE_HUMAN,
            routing_reason_code=reason_code,
            solver_path=SOLVER_PATH_HUMAN,
            human_review=True,
        )
        self.write_audit_log(
            "resolution.to_human",
            grievance_id=grievance_id,
            reason_code=reason_code,
        )

    def escalate_sla(self, grievance_id: str) -> None:
        self._store.update_grievance(grievance_id, sla_breached=True)
        self.notify_citizen(grievance_id, notify.SLA_NEAR_BREACH)
        self.write_audit_log(
            "resolution.sla_escalate",
            grievance_id=grievance_id,
            reason_code="SLA_BREACH",
        )
        self.send_to_human_review(grievance_id, reason_code="SLA_BREACH")

    def write_audit_log(
        self,
        action: str,
        *,
        grievance_id: str | None = None,
        actor: str = ACTOR_AI_SYSTEM,
        actor_type: str = ACTOR_AI_SYSTEM,
        reason_code: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self._store.write_audit_log(
            action,
            grievance_id=grievance_id,
            actor=actor,
            actor_type=actor_type,
            reason_code=reason_code,
            metadata=metadata or {},
        )

    # ------------------------------------------------------------------- loop --
    def solve(self, grievance_id: str) -> SolveOutcome:
        """Entry point for a freshly routed grievance.

        check_policy -> human? file referral + send_to_human_review ; else
        playbook -> dedup/link -> create_department_task -> notify -> audit.
        """
        grievance = self._store.get_grievance(grievance_id)
        if grievance is None:
            raise KeyError(grievance_id)
        outcome = SolveOutcome(
            grievance_id=grievance_id,
            solver_path=SOLVER_PATH_AI,
            lane=LANE_AI,
            reason_code="ELIGIBLE_AUTO",
        )
        policy = self.check_policy(grievance)
        entry = self.get_resolution_playbook(grievance.get("category_id"))

        if policy.needs_human or entry is None:
            # Human path. Locked/sensitive may still be FILED by the AI so the
            # department has the work order; closure stays human-only.
            outcome.solver_path = SOLVER_PATH_HUMAN
            outcome.lane = LANE_HUMAN
            outcome.human_review = True
            outcome.reason_code = policy.reason_code if entry is not None else "DEGRADED_POLICY"
            outcome.steps.append("check_policy:human")
            self.send_to_human_review(grievance_id, reason_code=outcome.reason_code)
            if entry is not None:
                due = _due_from(entry.default_sla_days)
                task = self.create_department_task(
                    grievance_id,
                    # The routed owner, not the playbook default: compound and
                    # misconduct cases belong to district coordination.
                    department_id=grievance.get("responsible_department_id") or entry.department_id,
                    action_type=entry.action_type,
                    due_at=due,
                    notes="Filed by AI; closure requires human review.",
                )
                outcome.task_id = task.task_id
                outcome.steps.append("file_task")
            self._store.update_grievance(
                grievance_id, solver_path=SOLVER_PATH_HUMAN, human_review=True
            )
            outcome.notified = self.notify_citizen(grievance_id, notify.TICKET_CREATED)
            outcome.steps.append("notify:ticket_created")
            return outcome

        # AI path — delegate to AutonomousResolutionAgent (multi-tool RAG + cluster + department dispatch).
        outcome.steps.append("check_policy:ai")
        from .agent import AutonomousResolutionAgent

        agent = AutonomousResolutionAgent(self)
        return agent.execute_ai_lane(grievance, entry, outcome, due_fn=_due_from)

    def on_task_done(self, grievance_id: str, task_id: str) -> str | None:
        """Officer marked the department task DONE -> ask the citizen to confirm."""
        task = self._store.get_task(task_id)
        if task is None or task.grievance_id != grievance_id:
            raise KeyError(task_id)
        if task.status != TASK_DONE:
            raise ValueError("task is not DONE")
        grievance = self._store.get_grievance(grievance_id) or {}
        if grievance.get("status") in ("CLOSED", "RESOLVED_PENDING_ACK"):
            return None
        self.notify_citizen(grievance_id, notify.TASK_UPDATE, task_state=TASK_DONE)
        entry = self.get_resolution_playbook(grievance.get("category_id"))
        # Locked / human-only: a human closes; do not auto-request citizen close.
        if entry is None or not entry.ai_closeable or grievance.get("sensitive") or grievance.get("identity_hiding"):
            self.send_to_human_review(grievance_id, reason_code="HUMAN_CLOSE_REQUIRED")
            return None
        return self.request_citizen_confirmation(grievance_id)

    def on_citizen_feedback(self, grievance_id: str, feedback: str) -> dict[str, Any]:
        """Citizen replied to the confirmation request.

        SATISFIED  -> AI auto-close (if AI-closeable), else human close.
        PARTIALLY  -> back to the human queue (not a full dispute).
        NOT_SATISFIED/DISPUTE -> reopen on dispute, human path.
        """
        feedback = (feedback or "").upper()
        grievance = self._store.get_grievance(grievance_id) or {}
        if grievance.get("status") != "RESOLVED_PENDING_ACK":
            raise ValueError("Case is not awaiting citizen confirmation")
        feedback = {"CONFIRM": FEEDBACK_SATISFIED, "DISPUTE": FEEDBACK_NOT_SATISFIED}.get(feedback, feedback)
        if feedback not in (FEEDBACK_SATISFIED, FEEDBACK_PARTIALLY, FEEDBACK_NOT_SATISFIED):
            raise ValueError("Unknown citizen feedback")
        self._store.update_grievance(grievance_id, citizen_feedback=feedback)
        if feedback in (FEEDBACK_NOT_SATISFIED, "DISPUTE", "NOT_SATISFIED"):
            return self.reopen_on_dispute(grievance_id)
        if feedback in (FEEDBACK_PARTIALLY, "PARTIALLY"):
            self.send_to_human_review(grievance_id, reason_code="PARTIAL_SATISFACTION")
            return self._store.get_grievance(grievance_id) or {}
        # SATISFIED / CONFIRM.
        grievance = self._store.get_grievance(grievance_id) or {}
        entry = self.get_resolution_playbook(grievance.get("category_id"))
        if (entry is None or not entry.ai_closeable or grievance.get("sensitive")
            or grievance.get("identity_hiding") or grievance.get("routing_lane") == LANE_HUMAN):
            self.send_to_human_review(grievance_id, reason_code="HUMAN_CLOSE_REQUIRED")
            return self._store.get_grievance(grievance_id) or {}
        return self.close_ticket(grievance_id, actor=ACTOR_AI_SYSTEM, ai_auto_closed=True)

    def on_sla_breach(self, grievance_id: str) -> None:
        self.escalate_sla(grievance_id)


def _iso(value: Any) -> str | None:
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _due_from(days: int, *, start: datetime | None = None) -> datetime:
    from datetime import timedelta

    return (start or _now()) + timedelta(days=max(1, int(days)))


__all__ = ["ResolutionSolver", "SolveOutcome", "PolicyOutcome", "LANE_AI", "LANE_HUMAN"]
