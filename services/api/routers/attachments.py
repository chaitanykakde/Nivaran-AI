"""Preview citizen-submitted supporting photos. No AI verdicts are attached."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from deps import get_repo
from domain.attachment_store import get_attachment_store
from guards.auth import extract_stream_token, require_stream_token
from guards.officer_auth import require_officer

router = APIRouter(tags=["attachments"])


def _authorize_grievance_attachment(
    repo,
    grievance_id: str,
    request: Request,
    token: str | None,
    *,
    kind: str = "citizen",
    receipt_token: str | None = None,
) -> None:
    grievance = repo.get_grievance(grievance_id)
    if grievance is None:
        return
    protected = getattr(grievance, "sensitive", False) or getattr(grievance, "identity_hiding", False)
    # Completion photos are part of the public status page. Citizen photos can show
    # homes and people, so they always need an officer login or the case receipt.
    if kind == "resolution_proof" and not protected:
        return
    if receipt_token and repo.verify_receipt(grievance_id, receipt_token):
        return
    auth_header = request.headers.get("authorization")
    if not auth_header and token:
        auth_header = f"Bearer {token}"
    principal = require_officer(auth_header)
    if principal.is_super_admin:
        return
    if principal.department_id and grievance.responsible_department_id != principal.department_id:
        raise HTTPException(status_code=403, detail="outside department scope")
    if principal.taluka_scope and getattr(grievance, "taluka_id", None) != principal.taluka_scope:
        raise HTTPException(status_code=403, detail="outside taluka scope")
    if protected and not principal.can_view_sensitive:
        raise HTTPException(status_code=403, detail="sensitive attachment hidden")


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
    else:
        _authorize_grievance_attachment(
            repo,
            record.grievance_id,
            request,
            token,
            kind=getattr(record, "kind", "citizen") or "citizen",
            receipt_token=receipt_token,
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
