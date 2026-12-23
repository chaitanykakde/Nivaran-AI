"""Officer/Admin routes (RBAC skeleton; full JWT RBAC is Part 2).

Read/triage + dispute-reopen. All require an officer token; guest stream_token /
receipt_token flows are untouched.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from nivaran_contracts import GrievanceStatusResponse

from deps import get_service
from guards.rbac import require_officer

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get(
    "/grievances/{grievance_id}",
    response_model=GrievanceStatusResponse,
    dependencies=[Depends(require_officer)],
)
def officer_view(grievance_id: str) -> GrievanceStatusResponse:
    """Officer triage view (reuses the scrubbed status projection)."""
    return get_service().get_status(grievance_id)


@router.post("/grievances/{grievance_id}/reopen", dependencies=[Depends(require_officer)])
def reopen(grievance_id: str) -> dict:
    """Reopen a DISPUTED grievance back to human review (IN_REVIEW)."""
    g = get_service().officer_reopen(grievance_id)
    return {"grievance_id": g.grievance_id, "status": g.status}


__all__ = ["router"]
