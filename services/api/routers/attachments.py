"""Preview citizen-submitted supporting photos. No AI verdicts are attached."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from deps import get_repo
from domain.attachment_store import get_attachment_store
from domain.citizen_auth import optional_citizen
from guards.auth import extract_stream_token, require_stream_token
from guards.officer_auth import require_officer
from domain import incident_desk as desk

router = APIRouter(tags=["attachments"])


def _authorize_grievance_attachment(
    repo,
    grievance_id: str,
    request: Request,
    token: str | None,
    *,
    receipt_token: str | None = None,
) -> None:
    grievance = repo.get_grievance(grievance_id)
    if grievance is None:
        raise HTTPException(status_code=404, detail="grievance not found")
    protected = getattr(grievance, "sensitive", False) or getattr(grievance, "identity_hiding", False)
    if receipt_token and repo.verify_receipt(grievance_id, receipt_token):
        return
    citizen = optional_citizen(request)
    if citizen is not None and grievance.citizen_id == citizen.citizen_id:
        return
    auth_header = request.headers.get("authorization")
    if not auth_header and token:
        auth_header = f"Bearer {token}"
    if not auth_header:
        raise HTTPException(status_code=401, detail="A case receipt or sign-in is required")
    principal = require_officer(auth_header)
    if principal.is_super_admin:
        return
    if not principal.is_resolving_officer and (getattr(grievance, "ext_metadata", None) or {}).get("department_assignment_pending"):
        raise HTTPException(status_code=403, detail="case is awaiting central assignment")
    if principal.department_id and grievance.responsible_department_id != principal.department_id:
        raise HTTPException(status_code=403, detail="outside department scope")
    if principal.taluka_scope and getattr(grievance, "taluka_id", None) != principal.taluka_scope:
        raise HTTPException(status_code=403, detail="outside taluka scope")
    if protected and not principal.can_review_protected_cases:
        raise HTTPException(status_code=403, detail="sensitive attachment hidden")


def _authorize_incident_attachment(record, request: Request, token: str | None, receipt: str | None):
    from .officer import _connect

    owner = optional_citizen(request)
    with _connect() as db:
        i = db.execute(
            """SELECT i.* FROM incidents i WHERE i.incident_id=COALESCE(%s::uuid,
               (SELECT g.incident_id FROM grievances g WHERE g.grievance_id=%s))""",
            (record.incident_id, record.grievance_id),
        ).fetchone()
        if not i:
            if record.grievance_id and record.kind == "citizen":
                _authorize_grievance_attachment(
                    get_repo(), record.grievance_id, request, token, receipt_token=receipt
                )
                return
            raise HTTPException(404, "Incident not found")
        # Citizen before photos are visible only to their own submitter.
        # Incident proof is visible to each citizen attached to that incident.
        members = db.execute(
            """SELECT grievance_id,citizen_id FROM grievances WHERE incident_id=%s
               AND (%s OR grievance_id=%s)""",
            (i["incident_id"], record.kind == "resolution_proof" and bool(record.incident_id), record.grievance_id),
        ).fetchall()
        repo = get_repo()
        if owner and any(str(m["citizen_id"]) == owner.citizen_id for m in members):
            return
        if receipt and any(repo.verify_receipt(m["grievance_id"],receipt) for m in members):
            return
        header = request.headers.get("authorization") or (f"Bearer {token}" if token else None)
        principal = require_officer(header)
        if principal.is_super_admin or principal.is_resolving_officer:
            if desk.protected(db,i) and not principal.can_review_protected_cases:
                raise HTTPException(403,"Protected incident access required")
            return
        desk.department(principal)
        if record.work_order_id:
            desk.order(db,record.work_order_id,principal)
            return
        if desk.protected(db,i) and not principal.can_review_protected_cases:
            raise HTTPException(403,"Protected incident access required")
        permitted=db.execute(
            """SELECT 1 FROM incident_work_orders WHERE incident_id=%s AND work_round=%s AND department_id=%s
               AND (%s::text IS NULL OR taluka_id=%s) AND status<>'RETURNED' AND NOT is_redacted""",
            (i["incident_id"],i["work_round"],principal.department_id,principal.taluka_scope,principal.taluka_scope),
        ).fetchone()
        if not permitted:
            raise HTTPException(403,"Outside work-order attachment scope")


def _serve(
    attachment_id: str,
    request: Request,
    stream_token: str | None,
    token: str | None = None,
    receipt_token: str | None = None,
) -> Response:
    repo = get_repo()
    record = repo.get_attachment(attachment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="attachment not found")
    if not record.grievance_id:
        if not record.draft_id:
            raise HTTPException(status_code=404, detail="attachment not found")
        tok = extract_stream_token(request, stream_token)
        require_stream_token(repo, record.draft_id, tok)
    elif desk.enabled():
        _authorize_incident_attachment(record, request, token, receipt_token or request.headers.get("X-Case-Receipt"))
    else:
        _authorize_grievance_attachment(
            repo,
            record.grievance_id,
            request,
            token,
            receipt_token=receipt_token or request.headers.get("X-Case-Receipt"),
        )
    try:
        data = get_attachment_store().read(record.storage_key)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=404, detail="attachment file missing") from exc
    return Response(
        content=data,
        media_type=record.mime_type,
        headers={"Cache-Control": "private, max-age=300"},
    )


@router.get("/api/attachments/{attachment_id}")
def preview_attachment(
    attachment_id: str,
    request: Request,
    stream_token: str | None = Query(default=None),
    token: str | None = Query(default=None),
    receipt_token: str | None = Query(default=None),
) -> Response:
    return _serve(attachment_id, request, stream_token, token, receipt_token)


@router.get("/attachments/{attachment_id}")
def preview_attachment_alias(
    attachment_id: str,
    request: Request,
    stream_token: str | None = Query(default=None),
    token: str | None = Query(default=None),
    receipt_token: str | None = Query(default=None),
) -> Response:
    return _serve(attachment_id, request, stream_token, token, receipt_token)


__all__ = ["router"]
