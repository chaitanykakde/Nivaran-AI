"""Officer/Admin routes. Writes are blocked for SUPER_ADMIN_READONLY."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from nivaran_contracts import GrievanceStatusResponse

from deps import get_repo, get_service
from guards.officer_auth import OfficerPrincipal, require_officer, require_officer_write

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _require_case_scope(grievance_id: str, principal: OfficerPrincipal) -> None:
    from .officer import _scope_grievance

    case = get_repo().get_grievance(grievance_id)
    if case is None:
        raise HTTPException(status_code=404, detail="grievance not found")
    _scope_grievance(principal, vars(case))


@router.get(
    "/grievances/{grievance_id}",
    response_model=GrievanceStatusResponse,
)
def officer_view(
    grievance_id: str, principal: OfficerPrincipal = Depends(require_officer),
) -> GrievanceStatusResponse:
    """Officer triage view (reuses the scrubbed status projection)."""
    _require_case_scope(grievance_id, principal)
    return get_service().get_status(grievance_id)


@router.post("/grievances/{grievance_id}/reopen")
def reopen(
    grievance_id: str,
    principal: OfficerPrincipal = Depends(require_officer),
) -> dict:
    """Reopen a DISPUTED grievance back to human review (IN_REVIEW)."""
    from domain.incident_desk import reject_legacy_workflow

    reject_legacy_workflow()
    require_officer_write(principal)
    _require_case_scope(grievance_id, principal)
    g = get_service().officer_reopen(grievance_id)
    return {"grievance_id": g.grievance_id, "status": g.status}


__all__ = ["router"]
