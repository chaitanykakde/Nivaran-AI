"""Deterministic Component 2/3 policy gate. Catalog flags only."""
# Imported as policy_gate from enrichment-worker; tests must put this dir first.

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
for extra in (_ROOT / "packages" / "catalog",):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from nivaran_catalog.locks import is_policy_locked  # noqa: E402
from nivaran_catalog.provider import CatalogProvider  # noqa: E402


@dataclass(frozen=True)
class PolicyDecision:
    category_id: str
    department_id: str
    sensitive: bool
    identity_hiding: bool
    auto_resolution_allowed: bool
    sla_days: int
    locked: bool
    reasons: tuple[str, ...]
    lane: str
    reason_code: str


def evaluate(
    catalog: CatalogProvider,
    *,
    category_id: str,
    department_id: str | None,
    status: str | None = None,
    context_health: str | None = None,
    is_compound: bool = False,
    unmapped_location: bool = False,
    llm_unavailable: bool = False,
    secondary_category_ids: tuple[str, ...] | list[str] = (),
    misconduct: bool = False,
) -> PolicyDecision:
    policy = catalog.category(category_id)
    if policy is None:
        return PolicyDecision(
            category_id=category_id,
            department_id=catalog.resolve_department(department_id),
            sensitive=True,
            identity_hiding=True,
            auto_resolution_allowed=False,
            sla_days=7,
            locked=True,
            reasons=("DEGRADED_POLICY",),
            lane="HUMAN_QUEUE",
            reason_code="DEGRADED_POLICY",
        )
    # Catalog wins over intake tags. D020 only when the category itself maps there,
    # or when the complaint is a compound multi-department hazard.
    # A misconduct allegation never goes to the department it accuses.
    dept = "D020" if is_compound or misconduct else catalog.resolve_department(policy.department_id)
    # A protected secondary issue protects the whole case.
    secondary = [p for p in (catalog.category(cid) for cid in secondary_category_ids) if p is not None]
    sensitive = policy.sensitive or any(p.sensitive for p in secondary)
    identity_hiding = policy.identity_hiding or misconduct or any(p.identity_hiding for p in secondary)
    locked, reasons = is_policy_locked(
        category_id=policy.category_id,
        sensitive=sensitive,
        identity_hiding=identity_hiding,
        auto_resolution_allowed=policy.auto_resolution_allowed,
        department_id=dept,
        status=status,
        context_health=context_health,
    )
    extra: list[str] = list(reasons)
    if is_compound:
        extra.append("MULTI_DEPT_COORDINATION")
        locked = True
    if unmapped_location:
        extra.append("UNMAPPED_LOCATION_TRIAGE")
        locked = True
    if llm_unavailable:
        extra.append("LLM_UNAVAILABLE")
        locked = True
    reasons = tuple(dict.fromkeys(extra))
    if misconduct:
        reason_code = "MISCONDUCT_ALLEGATION"
    elif unmapped_location:
        reason_code = "UNMAPPED_LOCATION_TRIAGE"
    elif llm_unavailable:
        reason_code = "LLM_UNAVAILABLE"
    elif is_compound:
        reason_code = "MULTI_DEPT_COORDINATION"
    else:
        reason_code = reasons[0] if reasons else "ELIGIBLE_AUTO"
    return PolicyDecision(
        category_id=policy.category_id,
        department_id=dept,
        sensitive=sensitive,
        identity_hiding=identity_hiding,
        auto_resolution_allowed=policy.auto_resolution_allowed,
        sla_days=policy.sla_days,
        locked=locked,
        reasons=reasons,
        lane="HUMAN_QUEUE" if locked else "AI_LANE",
        reason_code=reason_code,
    )
