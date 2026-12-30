"""Consume completion submissions without holding database locks during inference."""

import logging

from nivaran_catalog.tracing import trace_url_for
from nivaran_catalog.usage import record_usage_event, usage_context
import os

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agents.judge.evidence import fingerprints, jpeg_for_judge
from agents.judge.prechecks import reject_evidence
from agents.judge.service import judge
from agents.provider import Usage
from agents.telemetry import generation
from domain.attachment_store import get_attachment_store
from domain.incident_desk import mark_ready_for_approval
from nivaran_contracts.messaging import WorkOrderSubmitted
from nivaran_contracts.verification import JudgeVerdict, VerificationBrief
from nivaran_db.conn import connect
from services.tools.incident_actions import audit, close
from services.tools.outbox import claim, fence, finish
from services.tools.proof_policy import requires_visual_checklist, proof_context


logger = logging.getLogger(__name__)
# Below this the Judge asks for a revision even when the model says PASS.
PASS_CONFIDENCE = .6


def _revision(reason):
    return JudgeVerdict(verdict="REVISION_REQUESTED",confidence=0,matched_items=[],mismatch_reason=reason)


def _assess(row, before, after, fixture):
    from time import monotonic

    precheck_started = monotonic()
    brief = VerificationBrief.model_validate(row["verification_brief"])
    checklist = brief.department_checklists[row["department_id"]]
    cutoff = row["disputed_at"]
    visual = bool(before or cutoff or requires_visual_checklist(row["verification_brief"], row["department_id"]))
    if row.get("policy_evidence_mode") == "before_after":
        if not before:
            record_usage_event("PHOTO_PRECHECK", "deterministic", "", precheck_started, status="SHORT_CIRCUIT")
            return _revision("Current policy requires before and after evidence."), Usage("deterministic-precheck",None,None)
        visual = True
    elif row.get("policy_evidence_mode") == "officer_note":
        visual = bool(cutoff)
    storage = get_attachment_store() if visual else None
    if storage:
        for photo in before + after:
            if not photo["image_sha256"] or not photo["normalized_pixel_sha256"]:
                photo["image_sha256"],photo["normalized_pixel_sha256"]=fingerprints(storage.read(photo["storage_key"]))
    reason=reject_evidence(before,after,requires_visual=visual,disputed_at=cutoff)
    if reason:
        record_usage_event("PHOTO_PRECHECK", "deterministic", "", precheck_started, status="SHORT_CIRCUIT")
        return _revision(reason), Usage("deterministic-precheck",None,None)
    eligible=[photo for photo in after if not cutoff or photo["uploaded_at"]>cutoff]
    images=tuple(jpeg_for_judge(storage.read(photo["storage_key"]))
                 for photo in before[:1]+eligible[:1]) if visual else ()
    from services.tools.task_ownership import enabled as strengthened
    if strengthened() and visual and before and eligible:
        from agents.judge.evidence import visual_findings
        findings=visual_findings(storage.read(before[0]["storage_key"]),storage.read(eligible[0]["storage_key"]))
        if findings:
            record_usage_event("PHOTO_PRECHECK", "deterministic", "", precheck_started, status="SHORT_CIRCUIT")
            result=_revision("An officer should review whether these photos show a fresh repair at the same place.")
            return result.model_copy(update={"requires_human_review":True,"evidence_findings":list(findings)}), Usage("deterministic-precheck",None,None)
    record_usage_event("PHOTO_PRECHECK", "deterministic", "", precheck_started)
    items = [item.model_dump() for item in checklist]
    if not visual:
        for item in items:
            item["evidence_kind"] = "DOCUMENTED"
    verdict,usage=judge({"checklist":items,"completion_note":row["completion_note"],
                         "evidence_mode":"VISUAL" if visual else "DOCUMENTED",
                         "image_labels":(["Before","After"] if before else ["After"]) if images else [],
                         "intake_image_summary":before[0]["intake_image_summary"] if before else None},
                        images=images,fixture=fixture)
    if verdict.verdict=="PASS" and (verdict.confidence<PASS_CONFIDENCE or set(verdict.matched_items)!={item.id for item in checklist}):
        verdict=_revision("The evidence does not support every required checklist item at the verification threshold.")
    if strengthened() and visual and verdict.location_match != "SUPPORTED":
        verdict=verdict.model_copy(update={"verdict":"REVISION_REQUESTED","requires_human_review":True,
                  "evidence_findings":["LOCATION_UNCERTAIN" if verdict.location_match != "MISMATCH" else "LOCATION_MISMATCH"],
                  "mismatch_reason":"An officer needs to confirm that the evidence shows this location."})
    if strengthened() and visual and verdict.verdict == "PASS":
        # A model's scene assessment is advisory, not independent field verification.
        # Live negative controls showed that composite images can elicit false passes.
        verdict=verdict.model_copy(update={"requires_human_review":True,
            "evidence_findings":[*verdict.evidence_findings,"VISUAL_CONFIRMATION_REQUIRED"],
            "public_explanation":["An officer must confirm the visual evidence before this complaint can be resolved."]})
    return verdict,usage


def run_once(*, fixture=None):
    with connect() as db:
        db.row_factory=dict_row
        job=claim(db,"WORK_ORDER_SUBMITTED")
        if not job:
            return False
        event=WorkOrderSubmitted.model_validate(job["payload"])
        row=db.execute(
            """SELECT s.*,w.department_id,w.is_redacted,m.verification_brief,
               (SELECT max(disputed_at) FROM grievances WHERE incident_id=w.incident_id AND NOT is_historical) disputed_at,
               EXISTS(SELECT 1 FROM grievances WHERE incident_id=w.incident_id AND (sensitive OR identity_hiding)) protected
               FROM work_order_submissions s JOIN incident_work_orders w ON w.id=s.work_order_id
               JOIN incident_agent_memory m ON m.incident_id=w.incident_id AND m.work_round=s.work_round
                    AND m.brief_version=s.brief_version
               WHERE s.work_order_id=%s AND s.submission_version=%s""",
            (event.work_order_id,event.submission_version),
        ).fetchone()
        if row:
            row["policy_evidence_mode"] = proof_context(db,event.incident_id).get("evidence_mode")
        before=after=[]
        if row and not (row["is_redacted"] or row["protected"]):
            before=db.execute(
                """SELECT a.* FROM grievance_attachments a JOIN grievances g USING(grievance_id)
                   WHERE g.incident_id=%s AND NOT g.is_historical AND a.kind='citizen'
                   ORDER BY a.uploaded_at DESC,a.id""",(event.incident_id,),
            ).fetchall()
            evidence = {item["id"]:item for item in row["evidence"] if isinstance(item,dict)}
            attachment_ids = [item["id"] if isinstance(item,dict) else item for item in row["evidence"]]
            after=db.execute(
                """SELECT * FROM grievance_attachments WHERE work_order_id=%s AND id=ANY(%s::uuid[])
                   ORDER BY uploaded_at DESC,id""",(event.work_order_id,attachment_ids),
            ).fetchall()
            for photo in after:
                snapshot = evidence.get(str(photo["id"]))
                if snapshot:
                    photo["image_sha256"] = snapshot["image_sha256"]
                    photo["normalized_pixel_sha256"] = snapshot["normalized_pixel_sha256"]
    protected=bool(row and (row["is_redacted"] or row["protected"]))
    verdict=None
    usage=Usage("human-review",None,None)
    failed=False
    if row and not protected:
        try:
            with usage_context(incident_id=str(event.incident_id), trace_url=trace_url_for(str(event.incident_id))):
                verdict,usage=_assess(row,before,after,fixture)
        except Exception as exc:
            logger.warning("Verification attempt failed for order %s (%s)", event.work_order_id, type(exc).__name__)
            failed=True
    if verdict and usage.input_tokens is not None:
        generation(event.incident_id,"judge",usage,{"verdict":verdict.verdict,"confidence":verdict.confidence})
    with connect() as db:
        db.row_factory=dict_row
        from nivaran_catalog.live_policy import current
        current(db,lock=True)
        if not fence(db,job):
            return True
        incident=db.execute("SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE",(event.incident_id,)).fetchone()
        order=db.execute("SELECT * FROM incident_work_orders WHERE id=%s FOR UPDATE",(event.work_order_id,)).fetchone()
        if (not row or not incident or not order or incident["ai_taken_over_at"]
            or incident["work_round"]!=event.work_round or incident["workflow_version"]!=event.workflow_version
            or order["submission_version"]!=event.submission_version or order["status"]!="PENDING_VERIFICATION"):
            finish(db,job)
            return True
        if failed and job["retry_count"]<2:
            finish(db,job,retry=True)
            return True
        _apply(db,incident,order,event,verdict,usage,row["completion_note"],failed)
        finish(db,job)
    return True


def advance_verified_incident(db, incident, *, previously_verified=False):
    """Send a fully verified routine AI incident to its citizens."""
    iid = incident["incident_id"]
    legacy_wait = previously_verified and incident["status"] == "READY_FOR_CENTRAL_APPROVAL"
    if ((incident["routing_lane"] != "AI_LANE" and not legacy_wait) or incident["ai_taken_over_at"] or
            incident["is_private_isolated"] or incident["status"] not in
            {"WAITING_ON_DEPT", "PARTIALLY_RESOLVED", "READY_FOR_CENTRAL_APPROVAL"}):
        return False
    candidate = db.execute(
        """SELECT count(*) AS members,
                  bool_and(COALESCE(g.solver_path='AI' AND g.routing_reason_code='PLANNER_ADMITTED',false)) AS planner_owned,
                  bool_or(g.sensitive OR g.identity_hiding OR c.sensitive OR c.identity_hiding
                       OR NOT c.auto_resolution_allowed OR g.disputed_at IS NOT NULL
                       OR g.anon_relay_token IS NOT NULL OR g.needs_location_triage) AS review_required
           FROM grievances g JOIN category_master c USING(category_id)
           WHERE g.incident_id=%s AND NOT g.is_historical""", (iid,),
    ).fetchone()
    if not candidate["members"] or candidate["review_required"] or (legacy_wait and not candidate["planner_owned"]):
        return False
    orders = db.execute(
        """SELECT status, is_redacted, completion_note FROM incident_work_orders
           WHERE incident_id=%s AND work_round=%s AND superseded_by IS NULL ORDER BY id""", (iid, incident["work_round"]),
    ).fetchall()
    if not orders or any(order["status"] != "VERIFIED_PASS" or order["is_redacted"] for order in orders):
        return False
    note = "\n\n".join(order["completion_note"].strip() for order in orders if order["completion_note"])
    close(db, incident, note[:4000] or "The department reported completion and the Judge verified the work.")
    return True


def _apply(db,incident,order,event,verdict,usage,note,failed):
    iid=event.incident_id
    manual=bool(verdict and verdict.requires_human_review)
    rejected=bool(verdict and verdict.verdict=="REVISION_REQUESTED" and not manual)
    attempts=order["verification_attempts"]+int(rejected)
    state="WORK_COMPLETED" if manual else "REVISION_REQUESTED" if rejected else "VERIFIED_PASS" if verdict else "WORK_COMPLETED"
    db.execute(
        """UPDATE incident_work_orders SET status=%s,verification_attempts=%s,completion_note=%s,
           verified_at=CASE WHEN %s='VERIFIED_PASS' THEN now() ELSE NULL END,updated_at=now() WHERE id=%s""",
        (state,attempts,note,state,order["id"]),
    )
    db.execute(
        """UPDATE work_order_submissions SET judge_verdict=%s,reason_code=%s
           WHERE work_order_id=%s AND submission_version=%s""",
        (Jsonb(verdict.model_dump()) if verdict else None,"DEGRADED_JUDGE" if failed else state,order["id"],event.submission_version),
    )
    if verdict:
        stage = "judge.evidence_precheck" if usage.model == "deterministic-precheck" else "judge.apply"
        confidence = None if stage == "judge.evidence_precheck" else verdict.confidence
        audit(db,iid,stage,usage,confidence,verdict.mismatch_reason or "Required checklist items matched",decision="HUMAN_REVIEW" if manual else verdict.verdict,public_explanation=verdict.public_explanation)
    elif failed:
        audit(db,iid,"judge.degraded",usage,None,"Automated verification was unavailable. Addressal must verify the submission.",decision="HUMAN_REVIEW")
    if manual:
        db.execute("UPDATE incidents SET routing_lane='HUMAN_QUEUE',updated_at=now() WHERE incident_id=%s",(iid,))
        db.execute("UPDATE grievances SET routing_lane='HUMAN_QUEUE',human_review=true,routing_reason_code='EVIDENCE_REVIEW' WHERE incident_id=%s AND NOT is_historical",(iid,))
    if rejected:
        db.execute("UPDATE incidents SET updated_at=now() WHERE incident_id=%s",(iid,))
        return
    remaining=db.execute(
        """SELECT status FROM incident_work_orders WHERE incident_id=%s AND work_round=%s
           AND superseded_by IS NULL AND status NOT IN ('VERIFIED_PASS','WAIVED')""",(iid,event.work_round),
    ).fetchall()
    if not remaining and advance_verified_incident(db, incident):
        return
    if all(row["status"] == "WORK_COMPLETED" for row in remaining):
        mark_ready_for_approval(db, iid)
        audit(db, iid, "judge.addressal_review", Usage("workflow-policy", None, None), None,
              "Addressal review is required before citizen confirmation.", decision="HUMAN_REVIEW")



if __name__ == "__main__":
    import argparse
    import time

    parser = argparse.ArgumentParser()
    parser.add_argument("--advance-verified", metavar="INCIDENT_CODE",
                        help="Recheck one already-verified legacy incident for direct citizen confirmation")
    args = parser.parse_args()
    if args.advance_verified:
        with connect() as db:
            db.row_factory = dict_row
            incident = db.execute("SELECT * FROM incidents WHERE incident_code=%s FOR UPDATE",
                                  (args.advance_verified,)).fetchone()
            if not incident or not advance_verified_incident(db, incident, previously_verified=True):
                raise SystemExit("Incident is not eligible or is already awaiting confirmation")
            print("Verified incident moved to citizen confirmation.")
    elif os.getenv("NIVARAN_AGENT_WORKER_ONCE") == "1":
        run_once()
    else:
        logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
        while True:
            try:
                worked = run_once()
            except Exception:
                # For example a database restart. The lease returns the job to the queue.
                logger.exception("Worker cycle failed")
                time.sleep(5)
                continue
            if not worked:
                time.sleep(1)

