from datetime import datetime, timezone


def make_event(
    *,
    grievance_id: str,
    category_id: str = "C001",
    department_id: str = "D001",
    taluka: str | None = "Nanded",
    event_id: str | None = None,
):
    from nivaran_contracts import GrievanceSubmittedEvent, GrievanceSubmittedPayload

    payload = GrievanceSubmittedPayload(
        grievance_id=grievance_id,
        draft_id="draft-" + grievance_id,
        category_id=category_id,
        department_id=department_id,
        broad_location_taluka=taluka,
    )
    kwargs = {"payload": payload, "occurred_at": datetime.now(timezone.utc)}
    if event_id:
        kwargs["event_id"] = event_id
    else:
        kwargs["event_id"] = "evt-" + grievance_id
    return GrievanceSubmittedEvent(**kwargs)
