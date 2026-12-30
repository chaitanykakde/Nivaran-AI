"""Snapshot proof and schedule verification without running inference."""
from fastapi import HTTPException
from psycopg.types.json import Jsonb

from nivaran_contracts.messaging import WorkOrderSubmitted
from security import scrub_text
from services.tools.outbox import publish
from services.tools.proof_policy import (available_proof, proof_context, requires_proof,
                                         requires_visual_checklist, verification_brief)


def completion_text(note, answers, checklist):
    if answers is None:
        if not note:
            raise HTTPException(422, "Enter a completion note.")
        return scrub_text(note)
    if set(answers) != {item["id"] for item in checklist} or any(not value.strip() for value in answers.values()):
        raise HTTPException(422, "Answer every current checklist item before submitting.")
    sections = [f"{item['id']} — Officer response: {answers[item['id']].strip()}"
                for item in checklist]
    if note:
        sections.append("Additional note: " + note)
    return scrub_text("\n\n".join(sections))


def submit(db, order, note, *, answers=None, brief_version=None):
    from hashlib import sha256

    if order["status"] == "PENDING_VERIFICATION":
        return {"status":order["status"],"submission_version":order["submission_version"]}
    if order["status"] not in {"IN_PROGRESS","PARTIALLY_RESOLVED","REVISION_REQUESTED"}:
        raise HTTPException(409,"Work order is not ready for submission")
    if db.execute(
        """SELECT 1 FROM work_order_dependencies d JOIN incident_work_orders w ON w.id=d.predecessor_id
           WHERE d.successor_id=%s AND w.status NOT IN ('VERIFIED_PASS','WORK_COMPLETED','WAIVED')""",(order["id"],),
    ).fetchone():
        raise HTTPException(409,"A prerequisite department has outstanding work")
    iid=order["incident_id"]
    context = proof_context(db, iid)
    if context.get("evidence_mode") == "before_after" and not context["has_before"]:
        raise HTTPException(409, "Current policy requires a before photo as well as a fresh after-repair photo. Ask Addressal to review the missing baseline.")
    memory = verification_brief(db, iid, order["work_round"])
    brief = memory["verification_brief"] if memory else None
    if answers is not None and (not memory or memory["brief_version"] != brief_version):
        raise HTTPException(409, "The work checklist changed. Refresh and review the current checklist.")
    checklist = brief["department_checklists"].get(order["department_id"], []) if brief else []
    safe_note = completion_text(note, answers, checklist)
    submission_key = sha256(safe_note.encode()).hexdigest()
    rows = available_proof(db, order["id"], context["disputed_at"])
    if (requires_proof(context) or (context.get("evidence_mode") != "officer_note" and requires_visual_checklist(brief, order["department_id"]))) and not rows:
        raise HTTPException(409, "Upload a fresh after-repair photo before submitting this work order")
    if not memory:
        # Orders created before the rollout carry officer-authored instructions.
        current_orders = db.execute(
            "SELECT department_id,instructions FROM incident_work_orders WHERE incident_id=%s AND work_round=%s",
            (iid,order["work_round"]),
        ).fetchall()
        brief = {
            "expected_solution":"Complete the existing Addressal work orders.",
            "requires_visual_proof":requires_proof(context),
            "department_checklists":{
                item["department_id"]:[{"id":"assigned-work",
                    "requirement":scrub_text(item["instructions"])[:1000] or "Verify the assigned field work.",
                    "evidence_kind":"VISUAL" if requires_proof(context) else "DOCUMENTED"}]
                for item in current_orders
            },
        }
        memory = db.execute(
            """INSERT INTO incident_agent_memory(incident_id,work_round,brief_version,verification_brief)
               SELECT %s,%s,coalesce(max(brief_version),0)+1,%s
               FROM incident_agent_memory WHERE incident_id=%s AND work_round=%s
               RETURNING brief_version""",
            (iid,order["work_round"],Jsonb(brief),iid,order["work_round"]),
        ).fetchone()
    submission_key = sha256((submission_key + ":" + ",".join(str(row["id"]) for row in rows)).encode()).hexdigest()
    version=order["submission_version"]+1
    if order["status"] == "REVISION_REQUESTED":
        submission_key = f"{submission_key}:{version}"
    incident=db.execute("SELECT workflow_version FROM incidents WHERE incident_id=%s",(iid,)).fetchone()
    event=WorkOrderSubmitted(incident_id=iid,work_round=order["work_round"],workflow_version=incident["workflow_version"],
                             work_order_id=order["id"],submission_version=version)
    db.execute(
        """INSERT INTO work_order_submissions(work_order_id,submission_version,work_round,workflow_version,brief_version,submission_key,completion_note,evidence)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
        (order["id"],version,event.work_round,event.workflow_version,memory["brief_version"],submission_key,safe_note,
         Jsonb([{**row,"id":str(row["id"])} for row in rows])),
    )
    db.execute("UPDATE incident_work_orders SET status='PENDING_VERIFICATION',submission_version=%s,updated_at=now() WHERE id=%s",
               (version,order["id"]))
    taken_over = db.execute("SELECT ai_taken_over_at FROM incidents WHERE incident_id=%s",(iid,)).fetchone()
    if taken_over["ai_taken_over_at"]:
        db.execute("UPDATE incident_work_orders SET status='WORK_COMPLETED',completion_note=%s WHERE id=%s",
                   (safe_note,order["id"]))
        from domain.incident_desk import mark_ready_for_approval

        if not db.execute(
            """SELECT 1 FROM incident_work_orders WHERE incident_id=%s AND work_round=%s
               AND superseded_by IS NULL AND status NOT IN ('WORK_COMPLETED','WAIVED','VERIFIED_PASS')""",
            (iid, event.work_round),
        ).fetchone():
            mark_ready_for_approval(db, iid)
        return {"status":"WORK_COMPLETED","submission_version":version}
    publish(db,"WORK_ORDER_SUBMITTED",f"judge:{order['id']}:{version}",iid,event.model_dump(mode="json"))
    return {"status":"PENDING_VERIFICATION","submission_version":version}
