"""Officer/Admin routes. Writes are blocked for SUPER_ADMIN_READONLY."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from nivaran_contracts import GrievanceStatusResponse

from deps import get_service
from guards.officer_auth import OfficerPrincipal, require_officer, require_officer_write

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get(
    "/grievances/{grievance_id}",
    response_model=GrievanceStatusResponse,
    dependencies=[Depends(require_officer)],
)
def officer_view(grievance_id: str) -> GrievanceStatusResponse:
    """Officer triage view (reuses the scrubbed status projection)."""
    return get_service().get_status(grievance_id)


@router.post("/grievances/{grievance_id}/reopen")
def reopen(
    grievance_id: str,
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict:
    """Reopen a DISPUTED grievance back to human review (IN_REVIEW)."""
    require_officer_write(principal)
    g = get_service().officer_reopen(grievance_id)
    return {"grievance_id": g.grievance_id, "status": g.status}


__all__ = ["router"]
