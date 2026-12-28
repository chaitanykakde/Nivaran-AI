"""Addressal controls enqueue work. This API does not fetch or interpret documents."""
from datetime import datetime, timezone
import os
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from psycopg.types.json import Jsonb

from domain.incident_desk import central
from guards.officer_auth import OfficerPrincipal, require_officer
from nivaran_contracts.notices import NoticeSummary, ShortText
from nivaran_contracts.verification import Contract
from security import scrub_text
from .officer import _connect

router = APIRouter(prefix="/api/officer/official-notices",tags=["official notices"])
Principal = Annotated[OfficerPrincipal,Depends(require_officer)]
UPLOAD_LIMIT = 5*1024*1024


def access(principal, *, write=False):
    central(principal,write=write)
    if os.getenv("NIVARAN_OFFICIAL_NOTICES") != "1":
        raise HTTPException(404,"Official notices are disabled")


def queue(db, trigger, principal, *, title=None, body=None):
    result = db.execute(
        """INSERT INTO notice_sync_runs(trigger,requested_by,upload_title,upload_body)
           VALUES (%s,%s,%s,%s) RETURNING run_id,status""",
        (trigger,principal.username,title,body),
    ).fetchone()
    return result


@router.get("")
def list_notices(p: Principal):
    access(p)
    with _connect() as db:
        notices = db.execute("""SELECT notice_id,run_id,source_id,title,notice_type,summary_en,citizen_next_steps,
                                    department_ids,category_ids,taluka_scope,effective_from,valid_until,status,source_url
                             FROM official_dept_notices ORDER BY created_at DESC LIMIT 100""").fetchall()
        runs = db.execute("""SELECT run_id,trigger,status,summary,created_at,finished_at,upload_body IS NOT NULL AS has_upload
                            FROM notice_sync_runs ORDER BY created_at DESC LIMIT 20""").fetchall()
    return {"notices":notices,"runs":runs}


@router.post("/sync",status_code=202)
def request_sync(p: Principal):
    access(p,write=True)
    with _connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(481602)")
        pending=db.execute("""SELECT run_id,status FROM notice_sync_runs WHERE trigger='MANUAL'
                              AND status IN ('QUEUED','RUNNING') ORDER BY created_at LIMIT 1""").fetchone()
        return pending or queue(db,"MANUAL",p)


@router.get("/runs/{run_id}/upload")
def download_circular(run_id: UUID,p: Principal):
    access(p)
    with _connect() as db:
        record=db.execute("SELECT upload_body FROM notice_sync_runs WHERE run_id=%s AND trigger='UPLOAD'",(run_id,)).fetchone()
    if not record or not record["upload_body"]:
        raise HTTPException(404,"Uploaded circular not found")
    return Response(bytes(record["upload_body"]),media_type="application/octet-stream",
                    headers={"Content-Disposition":"attachment; filename=circular",
                             "X-Content-Type-Options":"nosniff","Cache-Control":"no-store"})


@router.post("/uploads",status_code=202)
async def upload_circular(p: Principal,file: UploadFile=File(...),title: str=Form(...)):
    access(p,write=True)
    body=await file.read(UPLOAD_LIMIT+1)
    if not body or len(body)>UPLOAD_LIMIT:
        raise HTTPException(413,"Select a non-empty circular up to 5 MB")
    if not body.startswith(b"%PDF-"):
        try:
            text=body.decode("utf-8")
            if "\0" in text or file.content_type not in {"text/plain","application/octet-stream"}:
                raise ValueError
        except ValueError as exc:
            raise HTTPException(415,"Select a PDF or UTF-8 text circular") from exc
    title=scrub_text(title.strip())[:300]
    if not title:
        raise HTTPException(422,"Enter a circular title")
    with _connect() as db:
        return queue(db,"UPLOAD",p,title=title,body=body)


class NoticeReview(Contract):
    decision: Literal["APPROVE","REJECT","REVOKE"]
    reason: ShortText
    summary: NoticeSummary | None = None


@router.post("/{notice_id}/review")
def review_notice(notice_id: UUID, request: NoticeReview, p: Principal):
    access(p,write=True)
    with _connect() as db:
        db.execute("""SELECT s.source_id FROM department_notice_sources s
                      JOIN official_dept_notices n USING(source_id) WHERE n.notice_id=%s FOR UPDATE OF s""",(notice_id,))
        row=db.execute("""SELECT n.*,s.enabled,s.source_kind,s.department_ids AS allowed_departments,
                                 s.taluka_ids AS allowed_talukas FROM official_dept_notices n
                          JOIN department_notice_sources s USING(source_id)
                          WHERE notice_id=%s FOR UPDATE OF n""",(notice_id,)).fetchone()
        if not row:
            raise HTTPException(404,"Notice not found")
        allowed={"ACTIVE"} if request.decision=="REVOKE" else {"PENDING_REVIEW","NEEDS_MANUAL_SUMMARY"}
        if row["status"] not in allowed:
            raise HTTPException(409,"This notice is no longer awaiting this action")
        if request.decision=="APPROVE" and db.execute(
            """SELECT 1 FROM official_dept_notices WHERE source_id=%s AND item_key=%s AND revision>%s""",
            (row["source_id"],row["item_key"],row["revision"]),
        ).fetchone():
            raise HTTPException(409,"A newer revision needs review")
        reason=scrub_text(request.reason)
        if request.decision=="APPROVE":
            data=request.summary
            start,end=data.window() if data else (None,None)
            if (not row["enabled"] or not data or not data.is_citizen_relevant or not data.notice_type
                or not data.summary_en or not data.department_ids or not data.category_ids or not data.taluka_scope
                or not start or not end or end<=datetime.now(timezone.utc)):
                raise HTTPException(422,"Enter a complete summary, scope, and valid dates")
            departments=set(data.department_ids)
            scope=set(data.taluka_scope)
            catalog=db.execute("SELECT responsible_department_id FROM category_master WHERE category_id=ANY(%s)",
                               (data.category_ids,)).fetchall()
            if (("ALL" in scope and len(scope)!=1) or len(catalog)!=len(set(data.category_ids))
                or any(item["responsible_department_id"] not in departments for item in catalog)
                or (row["source_kind"]!="UPLOAD" and not departments<=set(row["allowed_departments"]))
                or (row["allowed_talukas"] and not scope<=set(row["allowed_talukas"]))):
                raise HTTPException(422,"The review scope must match the catalog and source")
            db.execute("""UPDATE official_dept_notices SET status='SUPERSEDED',auto_resolve_eligible=false
                          WHERE source_id=%s AND item_key=%s AND status='ACTIVE'""",(row["source_id"],row["item_key"]))
            db.execute("""UPDATE official_dept_notices SET title=%s,notice_type=%s,summary_en=%s,
                          citizen_next_steps=%s,department_ids=%s,category_ids=%s,taluka_scope=%s,
                          effective_from=%s,valid_until=%s WHERE notice_id=%s""",
                       (scrub_text(data.title),data.notice_type,scrub_text(data.summary_en),
                        [scrub_text(step) for step in data.citizen_next_steps],data.department_ids,data.category_ids,
                        data.taluka_scope,start,end,notice_id))
        state={"APPROVE":"ACTIVE","REJECT":"REJECTED","REVOKE":"REVOKED"}[request.decision]
        db.execute("""UPDATE official_dept_notices SET status=%s,auto_resolve_eligible=false,reviewed_by=%s,review_note=%s
                      WHERE notice_id=%s""",(state,p.username,reason,notice_id))
        db.execute("""INSERT INTO audit_logs(actor,actor_type,actor_id,action,metadata)
                      VALUES ('HUMAN_OFFICER','HUMAN_OFFICER',%s,'notice.review',%s)""",
                   (p.username,Jsonb({"notice_id":str(notice_id),"decision":request.decision,"reason":reason})))
    return {"notice_id":notice_id,"status":state}
