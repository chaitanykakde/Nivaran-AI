"""Public grievance routes: read-only status lookup + Confirm/Dispute feedback."""

from __future__ import annotations

from fastapi import APIRouter, Query

from domain.draft_service import DraftServiceError

from nivaran_contracts import (
    FeedbackRequest,
    FeedbackResponse,
    GrievanceStatusResponse,
)

from deps import get_service

router = APIRouter(prefix="/api/grievances", tags=["grievances"])


@router.get("/{grievance_id}", response_model=GrievanceStatusResponse)
def get_status(grievance_id: str) -> GrievanceStatusResponse:
    """Public, read-only lookup by #GRV. No token, no identity exposed."""
    return get_service().get_status(grievance_id)


@router.post("/{grievance_id}/feedback", response_model=FeedbackResponse)
def feedback(
    grievance_id: str,
    req: FeedbackRequest,
    is_authenticated: bool = Query(default=False),
) -> FeedbackResponse:
    """Confirm/Dispute. A valid receipt_token is always required."""
    if is_authenticated:
        raise DraftServiceError("is_authenticated bypass is disabled; present receipt_token", 403)
    return get_service().feedback(grievance_id, req, is_authenticated=False)


__all__ = ["router"]
