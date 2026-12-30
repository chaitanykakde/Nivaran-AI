"""Exercise actual SLA publication, delivery and scoped HTTP inboxes."""

from services.tools import sla, sla_notifications


def verify_sla_delivery(lab, order_id, department_auth):
    with lab.connect() as db:
        before = db.execute(
            "SELECT due_at FROM incident_work_orders WHERE id=%s", (order_id,)
        ).fetchone()["due_at"]
        db.execute(
            "UPDATE incident_work_orders SET due_at=now()+interval '30 minutes' WHERE id=%s",
            (order_id,),
        )
        assert sla.scan_orders(db) >= 2
        assert sla_notifications.dispatch(db) >= 2
        assert sla_notifications.dispatch(db) == 0
    endpoint = "/api/officer/escalations/sla-notifications"
    staff = lab.call("GET", endpoint, headers=department_auth)["reminders"]
    assert any(str(r["work_order_id"]) == str(order_id) for r in staff)
    central = lab.call("GET", endpoint, headers=lab.central)["reminders"]
    assert any(
        str(r["work_order_id"]) == str(order_id) and r["audience_key"] == "ADDRESSAL"
        for r in central
    )
    with lab.connect() as db:
        db.execute(
            "UPDATE incident_work_orders SET due_at=%s WHERE id=%s", (before, order_id)
        )
    after = lab.call("GET", endpoint, headers=department_auth)["reminders"]
    assert not any(str(r["work_order_id"]) == str(order_id) for r in after)
    lab.check(
        "Cloud SLA watchdog→durable department/Addressal inbox→HTTP portal; idempotent delivery and superseded deadline hidden"
    )
