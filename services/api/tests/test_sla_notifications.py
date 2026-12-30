"""Real database delivery, obsolete-event suppression and transaction recovery."""
# ruff: noqa: F811  -- imported pytest fixture intentionally shares argument names.

import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb
from test_policy_runtime import (
    activate,
    insert_case,
    runtime,  # noqa: F401
)

from services.tools import sla, sla_notifications


def setup_order(db):
    activate(db, "V2", None)
    gid = insert_case(db)
    parent = db.execute(
        "SELECT incident_id FROM grievances WHERE grievance_id=%s", (gid,)
    ).fetchone()["incident_id"]
    db.execute(
        "UPDATE incidents SET routing_lane='AI_LANE',status='WAITING_ON_DEPT' WHERE incident_id=%s",
        (parent,),
    )
    order = db.execute(
        """INSERT INTO incident_work_orders(incident_id,department_id,work_round,instructions,due_at)
        SELECT incident_id,'D001',work_round,'Synthetic reminder test',now()-interval '1 minute'
        FROM incidents WHERE incident_id=%s RETURNING *""",
        (parent,),
    ).fetchone()
    assert sla.scan_orders(db) == 2
    return gid, order


def test_department_and_addressal_inbox_delivery_is_idempotent(runtime):
    with runtime() as db:
        _, order = setup_order(db)
        assert sla_notifications.dispatch(db) == 2
        assert sla_notifications.dispatch(db) == 0
        rows = db.execute(
            "SELECT * FROM sla_notifications ORDER BY audience_key"
        ).fetchall()
        assert {r["audience_key"] for r in rows} == {"D001", "ADDRESSAL"}
        assert {r["disposition"] for r in rows} == {"DELIVERED"}
        assert all(r["work_order_id"] == order["id"] for r in rows)
        # Replaying an acknowledged event must not duplicate the inbox receipt.
        db.execute(
            "UPDATE outbox_events SET status='PENDING' WHERE event_type LIKE 'SLA_%'"
        )
        assert sla_notifications.dispatch(db) == 2
        assert (
            db.execute("SELECT count(*) n FROM sla_notifications").fetchone()["n"] == 2
        )


@pytest.mark.parametrize("change", ["deadline", "round", "workflow", "completed"])
def test_obsolete_reminders_get_explicit_superseded_receipts(runtime, change):
    with runtime() as db:
        _, order = setup_order(db)
        if change == "deadline":
            db.execute(
                "UPDATE incident_work_orders SET due_at=due_at+interval '1 day' WHERE id=%s",
                (order["id"],),
            )
        elif change == "round":
            db.execute(
                "UPDATE incidents SET work_round=work_round+1 WHERE incident_id=%s",
                (order["incident_id"],),
            )
        elif change == "workflow":
            db.execute(
                "UPDATE incidents SET workflow_version=workflow_version+1 WHERE incident_id=%s",
                (order["incident_id"],),
            )
        else:
            db.execute(
                "UPDATE incident_work_orders SET status='WORK_COMPLETED' WHERE id=%s",
                (order["id"],),
            )
        assert sla_notifications.dispatch(db) == 2
        assert {
            r["disposition"]
            for r in db.execute("SELECT disposition FROM sla_notifications")
        } == {"SUPERSEDED"}


def test_failed_delivery_rolls_back_receipt_and_retries_then_succeeds(
    runtime, monkeypatch
):
    with runtime() as db:
        setup_order(db)
        original = sla_notifications.deliver

        def interrupted(cursor, job):
            original(cursor, job)
            raise RuntimeError("Synthetic connection interruption")

        monkeypatch.setattr(sla_notifications, "deliver", interrupted)
        assert sla_notifications.dispatch(db) == 0
        assert (
            db.execute("SELECT count(*) n FROM sla_notifications").fetchone()["n"] == 0
        )
        assert {
            r["status"]
            for r in db.execute(
                "SELECT status FROM outbox_events WHERE event_type LIKE 'SLA_%'"
            )
        } == {"PENDING"}
        db.execute(
            "UPDATE outbox_events SET next_attempt_at=now(),retry_count=4 WHERE event_type LIKE 'SLA_%'"
        )
        assert sla_notifications.dispatch(db) == 0
        assert {
            r["status"]
            for r in db.execute(
                "SELECT status FROM outbox_events WHERE event_type LIKE 'SLA_%'"
            )
        } == {"FAILED"}
        # Explicit operational retry preserves the event identifiers.
        monkeypatch.setattr(sla_notifications, "deliver", original)
        db.execute(
            "UPDATE outbox_events SET status='PENDING',next_attempt_at=now() WHERE event_type LIKE 'SLA_%'"
        )
        assert sla_notifications.dispatch(db) == 2


def test_wrong_audience_is_never_delivered(runtime):
    with runtime() as db:
        setup_order(db)
        db.execute(
            "UPDATE outbox_events SET payload=jsonb_set(payload,'{audience_key}',%s) WHERE event_type='SLA_DEPT_REMINDER'",
            (Jsonb("D003"),),
        )
        assert sla_notifications.dispatch(db) == 1
        assert (
            db.execute(
                "SELECT count(*) n FROM sla_notifications WHERE audience_key='D003'"
            ).fetchone()["n"]
            == 0
        )


def test_sla_inbox_api_scopes_department_taluka_and_protected_cases(
    runtime, monkeypatch
):
    from guards.officer_auth import OfficerPrincipal, issue_token
    from main import app

    monkeypatch.setenv("NIVARAN_ESCALATION", "1")
    monkeypatch.setenv("OFFICER_JWT_SECRET", "synthetic-sla-test-secret")
    with runtime() as db:
        gid, _order = setup_order(db)
        sla_notifications.dispatch(db)

    def headers(dept="D001", taluka=None, role="OFFICER", sensitive=False):
        return {
            "Authorization": "Bearer "
            + issue_token(
                OfficerPrincipal(
                    "synthetic", "synthetic", role, dept, taluka, sensitive
                )
            )
        }

    client = TestClient(app)
    path = "/api/officer/escalations/sla-notifications"
    assert client.get(path).status_code == 401
    assert len(client.get(path, headers=headers()).json()["reminders"]) == 1
    assert client.get(path, headers=headers("D002")).json()["reminders"] == []
    assert client.get(path, headers=headers(taluka="wrong")).json()["reminders"] == []
    assert (
        len(
            client.get(path, headers=headers(role="RESOLVING_OFFICER")).json()[
                "reminders"
            ]
        )
        == 2
    )
    with runtime() as db:
        db.execute("UPDATE grievances SET sensitive=true WHERE grievance_id=%s", (gid,))
    assert (
        client.get(path, headers=headers(role="RESOLVING_OFFICER")).json()["reminders"]
        == []
    )
    assert (
        len(
            client.get(
                path, headers=headers(role="RESOLVING_OFFICER", sensitive=True)
            ).json()["reminders"]
        )
        == 2
    )
