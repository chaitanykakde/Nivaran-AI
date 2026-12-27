"""Department-task lifecycle: pending -> in_progress -> done; illegal jumps blocked."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivaran_resolution.store import InMemoryResolutionStore
from nivaran_resolution.tasks import (
    DepartmentTask,
    TASK_BLOCKED,
    TASK_DONE,
    TASK_IN_PROGRESS,
    TASK_PENDING,
    can_transition,
)


def _store():
    store = InMemoryResolutionStore()
    store.seed_grievance("GRV-2026-000001", category_id="C001", responsible_department_id="D001")
    return store


def test_create_task_assigns_id_and_links_grievance():
    store = _store()
    task = store.create_department_task(
        DepartmentTask(task_id="", grievance_id="GRV-2026-000001", department_id="D001", action_type="repair")
    )
    assert task.task_id.startswith("TASK-")
    assert task.status == TASK_PENDING
    assert store.get_task_for_grievance("GRV-2026-000001").task_id == task.task_id


def test_legal_transitions():
    assert can_transition(TASK_PENDING, TASK_IN_PROGRESS)
    assert can_transition(TASK_IN_PROGRESS, TASK_DONE)
    assert can_transition(TASK_PENDING, TASK_DONE)
    assert can_transition(TASK_BLOCKED, TASK_IN_PROGRESS)


def test_illegal_transition_from_done_rejected():
    store = _store()
    task = store.create_department_task(
        DepartmentTask(task_id="", grievance_id="GRV-2026-000001", department_id="D001", action_type="repair")
    )
    store.set_task_status(task.task_id, TASK_DONE, actor="officer.d001")
    assert not can_transition(TASK_DONE, TASK_IN_PROGRESS)
    with pytest.raises(ValueError):
        store.set_task_status(task.task_id, TASK_IN_PROGRESS)


def test_mark_done_records_actor():
    store = _store()
    task = store.create_department_task(
        DepartmentTask(task_id="", grievance_id="GRV-2026-000001", department_id="D001", action_type="repair")
    )
    done = store.set_task_status(task.task_id, TASK_DONE, actor="officer.d001", notes="pothole filled")
    assert done.status == TASK_DONE
    assert done.assigned_officer == "officer.d001"
    assert done.notes == "pothole filled"
