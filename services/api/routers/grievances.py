"""Public grievance routes: read-only status lookup + Confirm/Dispute feedback."""

from __future__ import annotations

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from domain.draft_service import DraftServiceError

from nivaran_contracts import (
    FeedbackRequest,
    FeedbackResponse,
    GrievanceStatusResponse,
)

from deps import get_repo, get_service
from domain.citizen_auth import optional_citizen

router = APIRouter(prefix="/api/grievances", tags=["grievances"])


class ReceiptStatusRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    receipt_token: str = Field(min_length=16, max_length=256)


@router.post('/{grievance_id}/private-status', response_model=GrievanceStatusResponse)
def private_status(grievance_id: str, req: ReceiptStatusRequest) -> GrievanceStatusResponse:
    """Read-only capability verification for anonymous external integrations.

    Raw receipts are supplied in the body, never query URLs or logs. Invalid and
    nonexistent cases return the same error to avoid a verification oracle.
    """
    repo = get_repo()
    if not repo.verify_receipt(grievance_id, req.receipt_token):
        raise DraftServiceError('Valid case receipt required', 403)
    return get_service().get_status(grievance_id, include_citizen_photos=True)


@router.get("/{grievance_id}", response_model=GrievanceStatusResponse)
def get_status(grievance_id: str, request: Request) -> GrievanceStatusResponse:
    """Public projection. Owners and private receipt holders can see protected details."""
    repo = get_repo()
    record = repo.get_grievance(grievance_id)
    owner = optional_citizen(request)
    receipt = request.headers.get("X-Case-Receipt")
    authorized = bool(record and (
        (owner and owner.citizen_id == record.citizen_id)
        or (receipt and repo.verify_receipt(grievance_id, receipt))
    ))
    result = get_service().get_status(grievance_id, include_citizen_photos=authorized)
    if authorized or not (record and (record.sensitive or record.identity_hiding)):
        return result
    return GrievanceStatusResponse(
        grievance_id=grievance_id, status=result.status,
        submitted_at=result.submitted_at, last_update_at=result.last_update_at,
    )


@router.post("/{grievance_id}/feedback", response_model=FeedbackResponse)
def feedback(
    grievance_id: str,
    req: FeedbackRequest,
    request: Request,
    is_authenticated: bool = Query(default=False),
) -> FeedbackResponse:
    """Confirm/Dispute, authorized by EITHER a valid citizen JWT whose citizen_id
    owns the grievance, OR a valid receipt_token (anonymous tracking number)."""
    if is_authenticated:
        # Legacy query-string bypass stays disabled; use a Bearer citizen JWT.
        raise DraftServiceError("is_authenticated query bypass is disabled; present a citizen token or receipt_token", 403)
    citizen_authorized = False
    principal = optional_citizen(request)
    if principal is not None:
        g = get_repo().get_grievance(grievance_id)
        if g is not None and getattr(g, "citizen_id", None) == principal.citizen_id:
            citizen_authorized = True
    return get_service().feedback(
        grievance_id, req, is_authenticated=False, citizen_authorized=citizen_authorized
    )


__all__ = ["router"]
