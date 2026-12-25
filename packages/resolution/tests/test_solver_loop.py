"""AI solver loop: happy path, dispute, SLA escalation, locked-category filing."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivaran_resolution.notifier import AuditNotifier
from nivaran_resolution.solver import LANE_AI, LANE_HUMAN, ResolutionSolver
from nivaran_resolution.store import InMemoryResolutionStore
from nivaran_resolution.tasks import (
    ACTOR_AI_SYSTEM,
    SOLVER_PATH_AI,
    SOLVER_PATH_HUMAN,
    TASK_DONE,
    TASK_IN_PROGRESS,
)


def _solver():
    store = InMemoryResolutionStore()
    notifier = AuditNotifier()
    return ResolutionSolver(store, notifier=notifier), store, notifier


def _seed(store, gid="GRV-2026-000001", **kw):
    base = dict(category_id="C001", responsible_department_id="D001", status="SUBMITTED")
    base.update(kw)
    return store.seed_grievance(gid, **base)


def test_happy_path_ai_files_task_and_notifies():
    solver, store, notifier = _solver()
    _seed(store)
    outcome = solver.solve("GRV-2026-000001")
    assert outcome.solver_path == SOLVER_PATH_AI
    assert outcome.lane == LANE_AI
    assert outcome.task_id is not None
    g = store.get_grievance("GRV-2026-000001")
    assert g["status"] == "WAITING_ON_DEPT"
    assert g["department_task_id"] == outcome.task_id
    assert g["solver_path"] == SOLVER_PATH_AI
    # A TICKET_CREATED notification was recorded (audit-only).
    assert any(r.template == "TICKET_CREATED" for r in notifier.records)


def test_full_happy_path_officer_done_then_citizen_confirm_closes_as_ai():
    solver, store, notifier = _solver()
    _seed(store)
    outcome = solver.solve("GRV-2026-000001")
    task_id = outcome.task_id
    # Officer marks the department task done.
    store.set_task_status(task_id, TASK_IN_PROGRESS, actor="officer.d001")
    store.set_task_status(task_id, TASK_DONE, actor="officer.d001")
    solver.on_task_done("GRV-2026-000001", task_id)
    g = store.get_grievance("GRV-2026-000001")
    assert g["status"] == "RESOLVED_PENDING_ACK"
    # Citizen confirms satisfaction -> AI auto-close.
    closed = solver.on_citizen_feedback("GRV-2026-000001", "SATISFIED")
    assert closed["status"] == "CLOSED"
    assert closed["resolution_actor"] == ACTOR_AI_SYSTEM
    assert closed["ai_auto_closed"] is True
    assert closed["citizen_feedback"] == "SATISFIED"


def test_dispute_reopens_to_human_path():
    solver, store, notifier = _solver()
    _seed(store)
    outcome = solver.solve("GRV-2026-000001")
    _done(store, outcome.task_id)
    solver.on_task_done("GRV-2026-000001", outcome.task_id)
    result = solver.on_citizen_feedback("GRV-2026-000001", "NOT_SATISFIED")
    assert result["status"] == "DISPUTED"
    assert result["solver_path"] == SOLVER_PATH_HUMAN
    assert result["human_review"] is True
    assert result["routing_lane"] == LANE_HUMAN


def test_sla_breach_escalates_to_human():
    solver, store, notifier = _solver()
    _seed(store, sla_due_at=datetime.now(timezone.utc) - timedelta(days=1))
    g = store.get_grievance("GRV-2026-000001")
    assert solver.check_sla(g) is True
    solver.on_sla_breach("GRV-2026-000001")
    g = store.get_grievance("GRV-2026-000001")
    assert g["sla_breached"] is True
    assert g["routing_lane"] == LANE_HUMAN
    assert g["human_review"] is True
    assert any(r.template == "SLA_NEAR_BREACH" for r in notifier.records)


def test_locked_category_filed_by_ai_but_not_closed():
    solver, store, notifier = _solver()
    _seed(store, gid="GRV-2026-000777", category_id="C017", responsible_department_id="D017",
          sensitive=True, identity_hiding=True, anon_relay_token="ANON-abc")
    outcome = solver.solve("GRV-2026-000777")
    assert outcome.solver_path == SOLVER_PATH_HUMAN
    assert outcome.human_review is True
    # AI still FILED the referral task for the department.
    assert outcome.task_id is not None
    g = store.get_grievance("GRV-2026-000777")
    assert g["human_review"] is True
    # AI must NOT be able to close it.
    with pytest.raises(PermissionError):
        solver.close_ticket("GRV-2026-000777", actor=ACTOR_AI_SYSTEM, ai_auto_closed=True)
    # A human officer can close it.
    closed = solver.close_ticket("GRV-2026-000777", actor="HUMAN_OFFICER", resolution_text="Referred to Women Support Cell")
    assert closed["status"] == "CLOSED"
    assert closed["resolution_actor"] == "HUMAN_OFFICER"
    assert closed["ai_auto_closed"] is False


def test_notifications_are_pii_free_and_use_relay_for_sensitive():
    solver, store, notifier = _solver()
    _seed(store, gid="GRV-2026-000888", category_id="C017", responsible_department_id="D017",
          sensitive=True, identity_hiding=True, anon_relay_token="ANON-xyz")
    solver.solve("GRV-2026-000888")
    rec = next(r for r in notifier.records if r.template == "TICKET_CREATED")
    assert rec.context.get("relay") == "ANON-xyz"
    for forbidden in ("phone", "name", "address", "email"):
        assert forbidden not in rec.context


def test_duplicates_detected_via_cluster():
    solver, store, notifier = _solver()
    _seed(store, gid="GRV-2026-000001", duplicate_cluster_id="CLU-1")
    _seed(store, gid="GRV-2026-000002", duplicate_cluster_id="CLU-1", status="SUBMITTED")
    outcome = solver.solve("GRV-2026-000001")
    assert "GRV-2026-000002" in outcome.duplicates


def _done(store, task_id):
    from nivaran_resolution.tasks import TASK_DONE as _D, TASK_IN_PROGRESS as _P
    store.set_task_status(task_id, _P)
    store.set_task_status(task_id, _D)
    return True
