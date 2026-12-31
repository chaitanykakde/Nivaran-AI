"""Transactional incident desk operations. Callers keep one transaction per request."""
from __future__ import annotations

import os
from uuid import UUID, uuid4

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from guards.officer_auth import OfficerPrincipal, require_officer_write
from security import scrub_text
from services.tools.proof_policy import next_brief_version, proof_context, requires_proof, verification_brief


def enabled() -> bool:
    return os.getenv("NIVARAN_INCIDENT_DESKS", "0") == "1"


def reject_legacy_workflow() -> None:
    if enabled():
        raise HTTPException(403, "Use the incident desk for assignment and resolution")


def central(principal: OfficerPrincipal, *, write: bool = False) -> None:
    if not (principal.is_resolving_officer or principal.is_super_admin):
        raise HTTPException(403, "Addressal Officer access required")
    if write:
        require_officer_write(principal)


def department(principal: OfficerPrincipal) -> None:
    if principal.role != "OFFICER" or not principal.department_id:
        raise HTTPException(403, "Duty Officer, Supervisor or Senior Officer access required")


def incident(db, code: str, *, lock: bool = False):
    row = db.execute(
        "SELECT * FROM incidents WHERE incident_code=%s" + (" FOR UPDATE" if lock else ""), (code,),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Incident not found")
    return row


def protected(db, row) -> bool:
    return bool(row["is_private_isolated"] or db.execute(
        "SELECT 1 FROM grievances WHERE incident_id=%s AND (sensitive OR identity_hiding) LIMIT 1",
        (row["incident_id"],),
    ).fetchone())


def central_incident(db, code: str, principal: OfficerPrincipal, *, write: bool = False):
    central(principal, write=write)
    if write:
        from nivaran_catalog.live_policy import current
        current(db,lock=True)
    row = incident(db, code, lock=write)
    if protected(db, row) and not principal.can_review_protected_cases:
        raise HTTPException(403, "Protected incident access required")
    return row


def order(db, order_id: UUID, principal: OfficerPrincipal, *, lock: bool = False):
    department(principal)
    # Lock the parent before its orders, matching central approval and transfers.
    row = db.execute(
        """SELECT w.*, i.incident_code, i.work_round AS current_round
           FROM incident_work_orders w JOIN incidents i USING (incident_id) WHERE w.id=%s""",
        (order_id,),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Work order not found")
    if row["department_id"] != principal.department_id or (
        principal.taluka_scope and row["taluka_id"] != principal.taluka_scope
    ):
        raise HTTPException(403, "Outside work-order scope")
    if lock:
        incident(db, row["incident_code"], lock=True)
        row = db.execute(
            """SELECT w.*, i.incident_code, i.work_round AS current_round
               FROM incident_work_orders w JOIN incidents i USING (incident_id)
               WHERE w.id=%s FOR UPDATE OF w""", (order_id,),
        ).fetchone()
        if row["department_id"] != principal.department_id or (
            principal.taluka_scope and row["taluka_id"] != principal.taluka_scope
        ):
            raise HTTPException(403, "Outside work-order scope")
    if row["status"] == "RETURNED" or row["work_round"] != row["current_round"]:
        raise HTTPException(403, "Work order is no longer assigned")
    return row


def audit(db, row, principal: OfficerPrincipal, action: str, **metadata) -> None:
    db.execute(
        """INSERT INTO audit_logs(actor,actor_type,actor_id,incident_id,action,reason_code,metadata)
           VALUES (%s,'HUMAN_OFFICER',%s,%s,%s,%s,%s)""",
        (principal.username, principal.user_id, row["incident_id"], f"officer.{action}",
         action.upper(), Jsonb(metadata)),
    )


def work_orders(db, incident_id, round_number):
    return db.execute(
        "SELECT * FROM incident_work_orders WHERE incident_id=%s AND work_round=%s AND superseded_by IS NULL ORDER BY created_at,id",
        (incident_id, round_number),
    ).fetchall()


def add_orders(db, row, principal, departments, instructions, redacted, *, automated=False, extend_joint=False, department_instructions=None):
    allowed_states = {"OPEN", "IN_REVIEW", "REOPENED"}
    if extend_joint:
        allowed_states.update(("WAITING_ON_DEPT", "PARTIALLY_RESOLVED"))
    if row["routing_lane"] != ("AI_LANE" if automated else "HUMAN_QUEUE") or row["status"] not in allowed_states:
        raise HTTPException(409, "This incident is not open for department assignment")
    existing = work_orders(db, row["incident_id"], row["work_round"])
    if existing and not extend_joint:
        raise HTTPException(409, "This incident already has work orders for this review")
    assigned = {order["department_id"] for order in existing}
    departments = [department for department in departments if department not in assigned]
    if not departments:
        return existing
    all_departments = (assigned | set(departments)) - {"D020"}
    if extend_joint and len(all_departments) < 2:
        raise HTTPException(422, "A joint order requires at least two executing departments")
    found = db.execute("SELECT department_id FROM department_directory WHERE department_id=ANY(%s)", (departments,)).fetchall()
    if len(found) != len(departments):
        raise HTTPException(422, "Unknown department")
    joint_id = None
    if len(all_departments) > 1:
        joint_id = db.execute(
            """INSERT INTO joint_work_orders(incident_id,created_by) VALUES (%s,%s)
               ON CONFLICT (incident_id) DO UPDATE SET status='ACTIVE',updated_at=now() RETURNING id""",
            (row["incident_id"], principal.username),
        ).fetchone()["id"]
    if joint_id and existing:
        db.execute(
            """UPDATE incident_work_orders SET joint_work_order_id=%s
               WHERE id=ANY(%s::uuid[]) AND joint_work_order_id IS DISTINCT FROM %s""",
            (joint_id, [order["id"] for order in existing], joint_id),
        )
    photo_by_department = {department: requires_proof(proof_context(db, row["incident_id"], {
        "department_id": department, "joint_work_order_id": joint_id,
    })) for department in departments}
    department_instructions = department_instructions or {}
    notes = {dept: scrub_text(department_instructions.get(dept, instructions)) for dept in departments}
    for dept in departments:
        db.execute(
            """INSERT INTO incident_work_orders(incident_id,joint_work_order_id,work_round,department_id,
                   taluka_id,instructions,is_redacted,due_at,proof_required)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (row["incident_id"], joint_id, row["work_round"], dept, row["taluka_id"],
             notes[dept], redacted or protected(db, row), row["sla_deadline"], photo_by_department[dept]),
        )
    db.execute(
        "UPDATE incidents SET status=%s, department_id=%s, joint_work_order=%s, updated_at=now() WHERE incident_id=%s",
        ("PARTIALLY_RESOLVED" if row["status"] == "PARTIALLY_RESOLVED" else "WAITING_ON_DEPT",
         "D020" if joint_id else departments[0], bool(joint_id), row["incident_id"]),
    )
    if not existing:
        db.execute(
            """UPDATE grievances SET status='WAITING_ON_DEPT',routing_lane=%s,
               solver_path=%s, updated_at=now() WHERE incident_id=%s AND NOT is_historical""",
            ("AI_LANE" if automated else "HUMAN_QUEUE", "AI" if automated else "HUMAN", row["incident_id"]),
        )
    if not automated:
        audit(db, row, principal, "incident_dispatch", departments=departments, joint=bool(joint_id),
              added_to_existing=bool(existing))
    if not automated and os.getenv("NIVARAN_AGENT_WORKFLOW") == "1":
        latest = verification_brief(db, row["incident_id"], row["work_round"])
        note = scrub_text(instructions)
        brief = dict(latest["verification_brief"]) if latest else {
            "expected_solution": note, "requires_visual_proof": False, "department_checklists": {},
        }
        brief["requires_visual_proof"] |= any(photo_by_department.values())
        brief["department_checklists"] = {**brief["department_checklists"], **{
            department: [{"id": "assigned-work", "requirement": notes[department],
                          "evidence_kind": "VISUAL" if photo_by_department[department] else "DOCUMENTED"}]
            for department in departments
        }}
        db.execute(
            """INSERT INTO incident_agent_memory(incident_id,work_round,brief_version,verification_brief)
               VALUES (%s,%s,%s,%s)""",
            (row["incident_id"], row["work_round"], next_brief_version(db,row["incident_id"],row["work_round"]), Jsonb(brief)),
        )
    return work_orders(db, row["incident_id"], row["work_round"])


def transfer(db, row, principal, reason, department_id=None, *, returned_order=None):
    if row["status"] in ("CLOSED", "RESOLVED", "RESOLVED_PENDING_ACK"):
        raise HTTPException(409, "Resolved incident cannot be transferred")
    from services.tools.task_ownership import enabled as task_review_enabled
    if task_review_enabled():
        if returned_order:
            db.execute("UPDATE incident_work_orders SET status='RETURNED',updated_at=now() WHERE id=%s",(returned_order["id"],))
            db.execute("UPDATE incidents SET routing_lane='HUMAN_QUEUE',status='IN_REVIEW',updated_at=now() WHERE incident_id=%s",(row["incident_id"],))
            audit(db,row,principal,"task_returned",work_order_id=str(returned_order["id"]),reason=scrub_text(reason))
            return {"status":"IN_REVIEW","task_only":True}
        if work_orders(db,row["incident_id"],row["work_round"]):
            raise HTTPException(409,"Choose the individual task to reassign. Other teams can continue their work.")
    count = row["transfer_count"] + 1
    dest = "D020" if count >= 2 else department_id or row["department_id"]
    if not db.execute("SELECT 1 FROM department_directory WHERE department_id=%s", (dest,)).fetchone():
        raise HTTPException(422, "Unknown department")
    db.execute(
        """UPDATE incident_work_orders SET status='RETURNED',updated_at=now()
           WHERE incident_id=%s AND work_round=%s AND status IN ('ASSIGNED','IN_PROGRESS','PARTIALLY_RESOLVED','REVISION_REQUESTED')""",
        (row["incident_id"], row["work_round"]),
    )
    db.execute("UPDATE joint_work_orders SET status='SUPERSEDED',updated_at=now() WHERE incident_id=%s", (row["incident_id"],))
    db.execute(
        """UPDATE incidents SET transfer_count=%s, department_id=%s, work_round=work_round+1,
           status='IN_REVIEW', routing_lane='HUMAN_QUEUE', joint_work_order=false, updated_at=now() WHERE incident_id=%s""",
        (count, dest, row["incident_id"]),
    )
    db.execute(
        """UPDATE grievances SET status='IN_REVIEW',routing_lane='HUMAN_QUEUE',solver_path='HUMAN',
           routing_reason_code=%s,updated_at=now() WHERE incident_id=%s AND NOT is_historical""",
        ("D020_TRANSFER_ESCALATION" if count >= 2 else "CENTRAL_TRANSFER_REVIEW", row["incident_id"]),
    )
    details = {"reason": scrub_text(reason), "department_id": dest, "transfer_count": count,
               "work_round": row["work_round"]}
    if returned_order:
        details.update(returned_order_id=str(returned_order["id"]),
                       returned_by_department_id=returned_order["department_id"])
    audit(db, row, principal, "incident_transfer", **details)
    return {"transfer_count": count, "department_id": dest, "status": "IN_REVIEW"}


def reopen_resolution(db, row, principal, reason):
    if row["status"] not in {"RESOLVED_PENDING_ACK", "RESOLVED", "CLOSED", "READY_FOR_CENTRAL_APPROVAL"}:
        raise HTTPException(409, "This incident has no resolution to reopen")
    iid = row["incident_id"]
    db.execute(
        """UPDATE incidents SET status='REOPENED', routing_lane='HUMAN_QUEUE',
           work_round=work_round+1, workflow_version=workflow_version+1,
           resolved_at=NULL, joint_work_order=false, updated_at=now()
           WHERE incident_id=%s""", (iid,),
    )
    db.execute("UPDATE joint_work_orders SET status='SUPERSEDED' WHERE incident_id=%s", (iid,))
    db.execute(
        """UPDATE grievances SET status='REOPENED', routing_lane='HUMAN_QUEUE',
           routing_reason_code='ADDRESSAL_REOPEN', solver_path='HUMAN', human_review=true,
           resolved_at=NULL, resolution_text=NULL, resolution_actor=NULL,
           citizen_feedback='NONE', updated_at=now()
           WHERE incident_id=%s AND NOT is_historical""", (iid,),
    )
    from services.tools.policy_runtime import refresh_incident
    refresh_incident(db,iid)
    from services.tools.escalation import enabled as escalation_enabled, dispute
    if escalation_enabled():
        for member in db.execute("SELECT grievance_id FROM grievances WHERE incident_id=%s AND NOT is_historical ORDER BY grievance_id",(iid,)).fetchall():
            dispute(db,member["grievance_id"],trigger=f"officer-reopen:{row['workflow_version']+1}")
    audit(db, row, principal, "incident_resolution_reopened", reason=scrub_text(reason))
    return {"status": "REOPENED"}


def mark_ready_for_approval(db, incident_id):
    db.execute(
        """UPDATE incidents SET routing_lane='HUMAN_QUEUE',status='READY_FOR_CENTRAL_APPROVAL',
                  updated_at=now() WHERE incident_id=%s""", (incident_id,),
    )
    db.execute(
        """UPDATE grievances SET routing_lane='HUMAN_QUEUE',human_review=true,updated_at=now()
           WHERE incident_id=%s AND NOT is_historical""", (incident_id,),
    )


def approve(db, row, principal, note):
    orders = work_orders(db, row["incident_id"], row["work_round"])
    if row["status"] not in ("WAITING_ON_DEPT", "WORK_COMPLETED", "READY_FOR_CENTRAL_APPROVAL") or not orders or any(
        w["status"] not in ("WORK_COMPLETED", "WAIVED", "VERIFIED_PASS") for w in orders
    ):
        raise HTTPException(409, "Complete or waive all current work orders before approval")
    completed = [order for order in orders if order["status"] != "WAIVED"]
    if not completed and requires_proof(proof_context(db, row["incident_id"])):
        raise HTTPException(409, "This incident requires after-repair proof before approval")
    for order in completed:
        context = proof_context(db, row["incident_id"], order)
        cutoff = context["disputed_at"]
        if requires_proof(context) and not db.execute(
            """SELECT 1 FROM grievance_attachments WHERE work_order_id=%s AND kind='resolution_proof'
               AND (%s::timestamptz IS NULL OR uploaded_at>%s)""",
            (order["id"], cutoff, cutoff),
        ).fetchone():
            raise HTTPException(409, "Current after-repair proof is required for completed work orders")
    if any("human_verification_disposition" in order for order in orders):
        db.execute(
            """UPDATE incident_work_orders SET human_verification_disposition=%s
               WHERE incident_id=%s AND work_round=%s AND status='WORK_COMPLETED'""",
            (scrub_text(note),row["incident_id"],row["work_round"]),
        )
    return send_for_confirmation(db, row, principal, note, "incident_approve_resolution")


def can_resolve_directly(row, orders):
    return row["routing_lane"] == "HUMAN_QUEUE" and row["status"] in {"OPEN", "IN_REVIEW", "REOPENED"} and not orders


def direct_proof_required(db, row, prior_orders):
    return requires_proof(proof_context(db, row["incident_id"]))


def previous_orders(db, row):
    return db.execute(
        """SELECT * FROM incident_work_orders WHERE incident_id=%s AND work_round=(
               SELECT max(work_round) FROM incident_work_orders WHERE incident_id=%s AND work_round<%s)
           ORDER BY created_at,id""", (row["incident_id"], row["incident_id"], row["work_round"]),
    ).fetchall()


def send_for_confirmation(db, row, principal, note, action, **metadata):
    members = db.execute(
        """SELECT grievance_id, disputed_at, status FROM grievances
           WHERE incident_id=%s AND NOT is_historical FOR UPDATE""", (row["incident_id"],),
    ).fetchall()
    if not members:
        raise HTTPException(409, "Incident has no active citizen records")
    # A mixed protected cluster must be corrected before a whole-incident approval.
    if len(members) > 1 and protected(db, row):
        raise HTTPException(409, "Split protected grievances before approval")
    db.execute(
        "UPDATE incidents SET status='RESOLVED_PENDING_ACK',resolved_at=now(),updated_at=now() WHERE incident_id=%s",
        (row["incident_id"],),
    )
    db.execute("UPDATE joint_work_orders SET status='COMPLETED',updated_at=now() WHERE incident_id=%s AND status='ACTIVE'", (row["incident_id"],))
    db.execute(
        """UPDATE grievances SET status='RESOLVED_PENDING_ACK',resolution_text=%s,
           resolution_actor='HUMAN_OFFICER',resolved_at=now(),updated_at=now()
           WHERE incident_id=%s AND NOT is_historical""",
        (scrub_text(note), row["incident_id"]),
    )
    for member in members:
        gid = member["grievance_id"]
        db.execute(
            """INSERT INTO outbox_events (idempotency_key,event_type,aggregate_type,aggregate_id,payload)
               VALUES (%s,'CITIZEN_NOTIFY','GRIEVANCE',%s,%s) ON CONFLICT DO NOTHING""",
            (f"incident-approval:{row['incident_id']}:{row['work_round']}:{gid}", gid,
             Jsonb({"grievance_id": gid, "template": "CONFIRMATION_REQUEST"})),
        )
    audit(db, row, principal, action, work_round=row["work_round"],
          receipts=[m["grievance_id"] for m in members], **metadata)
    return {"status":"RESOLVED_PENDING_ACK","grievance_ids":[m["grievance_id"] for m in members]}


def split_member(db, row, member, *, dispute=False):
    new_id = db.execute(
        "SELECT incident_desk_allocate(g,%s) AS id FROM grievances g WHERE grievance_id=%s",
        (row["incident_id"], member["grievance_id"]),
    ).fetchone()["id"]
    code = db.execute("SELECT incident_code FROM incidents WHERE incident_id=%s", (new_id,)).fetchone()["incident_code"]
    if not dispute:
        db.execute("UPDATE incidents SET status='IN_REVIEW' WHERE incident_id=%s", (new_id,))
    db.execute(
        """UPDATE grievances SET incident_id=%s,duplicate_cluster_id=%s,routing_lane='HUMAN_QUEUE',
           routing_reason_code=%s,solver_path='HUMAN',updated_at=now(),
           ext_metadata=jsonb_set(ext_metadata,'{department_assignment_pending}','true')
           WHERE grievance_id=%s""",
        (new_id, code, "DISPUTE_REOPEN" if dispute else "CENTRAL_SPLIT", member["grievance_id"]),
    )
    db.execute(
        """UPDATE incidents SET member_count=(SELECT count(*) FROM grievances WHERE incident_id=%s)
           WHERE incident_id=%s""",
        (row["incident_id"], row["incident_id"]),
    )
    return {"incident_id": new_id, "incident_code": code}


def safe_alias() -> str:
    return f"ANON-{uuid4().hex[:12].upper()}"
