"""Resolution worker: runs the AI solver loop on freshly routed grievances.

Entry points
------------
- ``resolve_grievance(grievance_id)`` — run the full solve() for one grievance
  (correct department gets a task, citizen notified, audit written). Idempotent:
  a grievance that already has a solver_path is skipped.
- ``complete_department_task(task_id, actor)`` — officer marked a task done;
  drive the citizen-confirmation step.
- ``apply_citizen_feedback(grievance_id, feedback)`` — close (AI) or reopen.
- ``sweep_sla(now)`` — escalate grievances past their SLA to the human queue.
- ``main()`` — batch-scan unresolved routed grievances and solve them.

The worker never does field work; it only files tasks and records actions.
"""

from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parents[1]
for _extra in (
    _HERE,
    _ROOT / "packages" / "resolution",
    _ROOT / "packages" / "catalog",
    _ROOT / "packages" / "db",
    _ROOT / "packages" / "contracts",
):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from pg_store import PgResolutionStore, connect  # noqa: E402

from nivaran_resolution.notifier import AuditNotifier, SLA_NEAR_BREACH  # noqa: E402
from nivaran_resolution.solver import ResolutionSolver  # noqa: E402

from nivaran_catalog.tracing import record_span  # noqa: E402

logger = logging.getLogger("nivaran.resolution")


def _catalog():
    try:
        from nivaran_catalog.provider import CatalogProvider

        return CatalogProvider()
    except Exception:  # pragma: no cover - catalog optional
        return None


def _build_solver(conn) -> ResolutionSolver:
    store = PgResolutionStore(conn)
    # Production notifier: audit-only, writes a PII-free outbox row per notification.
    notifier = AuditNotifier(sink=store.record_notification)
    return ResolutionSolver(store, notifier=notifier, catalog=_catalog())


def resolve_authorized_demo_case(conn, solver: ResolutionSolver, grievance: dict[str, Any]) -> dict[str, Any]:
    """Execute one pre-authorized correction in the synthetic directory."""
    gid = grievance["grievance_id"]
    policy = solver.check_policy(grievance)
    action = None
    if os.environ.get("DEMO_RESOLUTION_ENABLED") == "1" and not policy.needs_human:
        action = conn.execute(
            """SELECT entry_id, approved_phone FROM demo_resolution_authorizations
               WHERE grievance_id = %s AND applied_at IS NULL FOR UPDATE""",
            (gid,),
        ).fetchone()
    if action is None:
        solver.send_to_human_review(gid, reason_code=policy.reason_code if policy.needs_human else "HUMAN_ACTION_REQUIRED")
        return {"lane": "HUMAN_QUEUE", "verified": False}

    entry_id, approved_phone = action["entry_id"], action["approved_phone"]
    with conn.transaction():
        conn.execute(
            "UPDATE demo_service_directory SET public_phone = %s WHERE entry_id = %s",
            (approved_phone, entry_id),
        )
        verified = conn.execute(
            "SELECT public_phone FROM demo_service_directory WHERE entry_id = %s", (entry_id,),
        ).fetchone()
        if not verified or verified["public_phone"] != approved_phone:
            raise RuntimeError("Synthetic directory read-back did not match")
        conn.execute(
            "UPDATE demo_resolution_authorizations SET applied_at = NOW() WHERE grievance_id = %s",
            (gid,),
        )
        solver._store.update_grievance(
            gid, solver_path="AI", resolution_actor="AI_SYSTEM",
            resolution_text="The public service directory entry was corrected and verified in the demo.",
            status="RESOLVED_PENDING_ACK",
        )
        solver.write_audit_log(
            "resolution.demo_directory_verified", grievance_id=gid,
            reason_code="DEMO_DIRECTORY_VERIFIED", metadata={"entry_id": entry_id, "verified": True},
        )
        solver.request_citizen_confirmation(gid)
    return {"lane": "AI_LANE", "verified": True}


def resolve_grievance(grievance_id: str, *, force: bool = False) -> dict[str, Any] | None:
    """Solve one grievance. Returns the SolveOutcome dict, or None if skipped."""
    if os.getenv("NIVARAN_AGENT_WORKFLOW") == "1":
        return None
    with connect() as conn:
        store = PgResolutionStore(conn)
        grievance = store.get_grievance(grievance_id)
        if grievance is None:
            logger.warning("resolve: grievance %s not found", grievance_id)
            return None
        incident_mode = os.getenv("NIVARAN_INCIDENT_DESKS") == "1"
        incident_id = grievance.get("incident_id")
        if incident_mode:
            if not incident_id:
                return None
            parent = conn.execute(
                """SELECT routing_lane,ai_taken_over_at,status,member_count FROM incidents
                   WHERE incident_id=%s FOR UPDATE""",(incident_id,),
            ).fetchone()
            if (not parent or parent["routing_lane"]!="AI_LANE" or parent["ai_taken_over_at"]
                or parent["status"] not in ("OPEN","IN_REVIEW") or parent["member_count"]!=1):
                return None
            grievance = conn.execute("SELECT * FROM grievances WHERE grievance_id=%s FOR UPDATE",(grievance_id,)).fetchone()
            if not grievance or grievance["incident_id"]!=incident_id or grievance["routing_lane"]!="AI_LANE":
                return None
        if grievance.get("solver_path") and not force:
            logger.info("resolve: grievance %s already has solver_path; skipping", grievance_id)
            return None
        solver = _build_solver(conn)
        if incident_mode or (grievance.get("ext_metadata") or {}).get("department_assignment_pending"):
            if grievance.get("routing_lane") != "AI_LANE":
                return None
            grievance = conn.execute(
                "SELECT * FROM grievances WHERE grievance_id = %s FOR UPDATE", (grievance_id,),
            ).fetchone()
            if not grievance or grievance.get("solver_path") or grievance.get("routing_lane") != "AI_LANE":
                return None
            try:
                with conn.transaction():
                    result = resolve_authorized_demo_case(conn, solver, grievance)
            except Exception:
                logger.exception("Synthetic action failed for %s", grievance_id)
                solver.send_to_human_review(grievance_id, reason_code="ACTION_VERIFICATION_FAILED")
                result = {"lane": "HUMAN_QUEUE", "verified": False}
            if incident_mode:
                conn.execute(
                    "UPDATE incidents SET routing_lane=%s,status=%s,updated_at=now() WHERE incident_id=%s",
                    (result["lane"], "RESOLVED_PENDING_ACK" if result["verified"] else "IN_REVIEW", incident_id),
                )
            conn.commit()
            record_span(
                str(grievance.get("draft_id") or grievance_id), "resolution.agent_result",
                as_type="agent", output=result, grievance_id=grievance_id,
                sensitive=bool(grievance.get("sensitive") or grievance.get("identity_hiding")),
            )
            return result
        outcome = solver.solve(grievance_id)
        conn.commit()
        logger.info(
            "resolved grievance_id=%s path=%s lane=%s task=%s",
            grievance_id, outcome.solver_path, outcome.lane, outcome.task_id,
        )
        return outcome.as_dict()


def complete_department_task(task_id: str, *, actor: str, notes: str | None = None) -> dict[str, Any] | None:
    """Officer-facing: mark a department task done, then drive confirmation."""
    from nivaran_resolution.tasks import TASK_DONE

    with connect() as conn:
        store = PgResolutionStore(conn)
        task = store.get_task(task_id)
        if task is None:
            logger.warning("complete: task %s not found", task_id)
            return None
        store.set_task_status(task_id, TASK_DONE, actor=actor, notes=notes)
        solver = _build_solver(conn)
        delivery = solver.on_task_done(task.grievance_id, task_id)
        conn.commit()
        return {"grievance_id": task.grievance_id, "task_id": task_id, "notified": delivery}


def apply_citizen_feedback(grievance_id: str, feedback: str) -> dict[str, Any] | None:
    with connect() as conn:
        store = PgResolutionStore(conn)
        if store.get_grievance(grievance_id) is None:
            return None
        solver = _build_solver(conn)
        result = solver.on_citizen_feedback(grievance_id, feedback)
        conn.commit()
        return result


def sweep_sla(*, now: datetime | None = None, limit: int = 200) -> list[str]:
    """Escalate grievances past SLA (open, not already breached) to the human queue."""
    now = now or datetime.now(timezone.utc)
    escalated: list[str] = []
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT grievance_id, incident_id FROM grievances
            WHERE sla_due_at IS NOT NULL
              AND sla_due_at < %s
              AND sla_breached = FALSE
              AND status NOT IN ('RESOLVED', 'CLOSED', 'RESOLVED_PENDING_ACK', 'DISPUTED')
            ORDER BY incident_id, sla_due_at ASC
            LIMIT %s
            """,
            (now, limit),
        ).fetchall()
        solver = _build_solver(conn)
        incident_mode = os.getenv("NIVARAN_INCIDENT_DESKS") == "1"
        for row in rows:
            gid = row["grievance_id"]
            if not incident_mode or row["incident_id"] is None:
                solver.on_sla_breach(gid)
                escalated.append(gid)
                continue
            incident_id = row["incident_id"]
            parent = conn.execute(
                "SELECT status FROM incidents WHERE incident_id=%s FOR UPDATE", (incident_id,),
            ).fetchone()
            if parent is None or parent["status"] in ("RESOLVED", "CLOSED", "RESOLVED_PENDING_ACK"):
                continue
            if not conn.execute(
                """UPDATE grievances SET sla_breached=true WHERE grievance_id=%s AND incident_id=%s
                   AND NOT sla_breached AND status NOT IN ('RESOLVED','CLOSED','RESOLVED_PENDING_ACK','DISPUTED')
                   RETURNING grievance_id""",
                (gid, incident_id),
            ).fetchone():
                continue
            conn.execute("UPDATE incidents SET routing_lane='HUMAN_QUEUE',updated_at=now() WHERE incident_id=%s", (incident_id,))
            conn.execute(
                """UPDATE grievances SET routing_lane='HUMAN_QUEUE',human_review=true,
                   routing_reason_code='SLA_BREACH' WHERE incident_id=%s""", (incident_id,),
            )
            solver.notify_citizen(gid, SLA_NEAR_BREACH)
            solver.write_audit_log("resolution.sla_escalate", grievance_id=gid, reason_code="SLA_BREACH")
            escalated.append(gid)
        conn.commit()
    return escalated


def main() -> int:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    limit = int(os.environ.get("RESOLUTION_BATCH_LIMIT", "100"))
    solved: list[str] = []
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT grievance_id FROM grievances
            WHERE solver_path IS NULL
              AND routing_lane IS NOT NULL
              AND (
                  (ext_metadata->>'department_assignment_pending') IS DISTINCT FROM 'true'
                  OR routing_lane = 'AI_LANE'
              )
              AND is_historical = FALSE
              AND status IN ('SUBMITTED', 'OPEN', 'IN_REVIEW')
            ORDER BY submitted_at ASC
            LIMIT %s
            """,
            (limit,),
        ).fetchall()
        gids = [r["grievance_id"] if isinstance(r, dict) else r[0] for r in rows]
    for gid in gids:
        try:
            resolve_grievance(gid)
            solved.append(gid)
        except Exception:  # pragma: no cover - keep sweeping on a single failure
            logger.exception("resolve failed for %s", gid)
    logger.info("resolution batch solved=%d", len(solved))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
