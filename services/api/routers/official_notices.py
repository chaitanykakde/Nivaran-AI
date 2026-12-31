"""Addressal controls enqueue work. This API does not fetch or interpret documents."""
from datetime import datetime, timezone
from hashlib import sha256
import re
import os
from typing import Annotated, Literal
from uuid import UUID
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from psycopg.types.json import Jsonb
from pydantic import Field, ValidationError

from domain.incident_desk import central, department
from guards.officer_auth import OfficerPrincipal, require_officer, require_officer_write
from nivaran_contracts.notices import ADVISORY_DEPARTMENTS, LOCKED_CATEGORIES, NoticeSummary, ShortText, official_url
from nivaran_contracts.verification import Contract
from services.tools.notice_read import OFFICER_OUTAGE_AUTHORITY, invalidate_notice_cache
from security import scrub_text
from .officer import _connect

router = APIRouter(prefix="/api/officer/official-notices",tags=["official notices"])
Principal = Annotated[OfficerPrincipal,Depends(require_officer)]
UPLOAD_LIMIT = 5*1024*1024
DEPARTMENT_OWNERSHIP = """
    n.department_ids = ARRAY[%s]::text[]
    AND starts_with(n.item_key, 'department:' || %s || ':')
    AND (%s::text IS NULL OR n.taluka_scope = ARRAY[%s]::text[])
"""


def access(principal, *, write=False):
    central(principal,write=write)
    if os.getenv("NIVARAN_OFFICIAL_NOTICES") != "1":
        raise HTTPException(404,"Official notices are disabled")


def queue(db, trigger, principal, *, title=None, body=None, source_id=None):
    result = db.execute(
        """INSERT INTO notice_sync_runs(trigger,requested_by,upload_title,upload_body,requested_source_id)
           VALUES (%s,%s,%s,%s,%s) RETURNING run_id,status""",
        (trigger,principal.username,title,body,source_id),
    ).fetchone()
    return result


def notice_scope(db, data, source, *, department_id=None, taluka_id=None, department_publication=False):
    start, end = data.window()
    departments, scope = set(data.department_ids), set(data.taluka_scope)
    catalog = db.execute(
        "SELECT responsible_department_id FROM category_master WHERE category_id=ANY(%s)", (data.category_ids,),
    ).fetchall()
    if ((not source["enabled"] and not department_publication) or not data.is_citizen_relevant or not data.notice_type or not data.summary_en
            or not departments or not scope or not start or not end or end <= datetime.now(timezone.utc)
            or ("ALL" in scope and len(scope) != 1)
            or len(catalog) != len(set(data.category_ids))
            or any(row["responsible_department_id"] not in departments for row in catalog)
            or (source["source_kind"] != "UPLOAD" and not departments <= set(source["allowed_departments"]))
            or (source["allowed_talukas"] and not scope <= set(source["allowed_talukas"]))
            or (department_id and departments != {department_id})
            or (taluka_id and scope != {taluka_id})):
        raise HTTPException(422, "Use a valid date window and match the publishing department, categories, and taluka scope.")
    return start, end


@router.get("")
def list_notices(p: Principal):
    scoped = p.role == "OFFICER"
    if scoped:
        department(p)
        if os.getenv("NIVARAN_OFFICIAL_NOTICES") != "1":
            raise HTTPException(404, "Official notices are disabled")
    else:
        access(p)
    with _connect() as db:
        notices = db.execute(f"""SELECT n.notice_id,n.run_id,n.source_id,n.title,n.notice_type,n.summary_en,n.citizen_next_steps,
                                    n.department_ids,n.category_ids,n.taluka_scope,n.effective_from,n.valid_until,n.source_url,
                                    (%s AND status='ACTIVE' AND valid_until>now()
                                        AND ({DEPARTMENT_OWNERSHIP})) AS can_delete,
                                    match_terms, (n.auto_resolve_eligible OR {OFFICER_OUTAGE_AUTHORITY}) AND status='ACTIVE'
                                        AND effective_from<=now() AND valid_until>now() AS auto_resolve_eligible,
                                    CASE WHEN status='ACTIVE' AND valid_until<=now() THEN 'EXPIRED'
                                         WHEN status='ACTIVE' AND effective_from>now() THEN 'SCHEDULED'
                                         ELSE status END AS status
                             FROM official_dept_notices n JOIN department_notice_sources s USING(source_id)
                             WHERE (NOT %s OR (n.department_ids @> ARRAY[%s]::text[]
                                    AND status IN ('ACTIVE','EXPIRED','REVOKED','SUPERSEDED')))
                               AND (%s::text IS NULL OR n.taluka_scope && ARRAY[%s,'ALL']::text[])
                             ORDER BY n.created_at DESC LIMIT 100""",
                             (scoped, p.department_id, p.department_id, p.taluka_scope, p.taluka_scope,
                              scoped, p.department_id, p.taluka_scope if scoped else None, p.taluka_scope)).fetchall()
        runs = [] if scoped else db.execute("""SELECT run_id,trigger,status,summary,created_at,finished_at,upload_body IS NOT NULL AS has_upload
                             FROM notice_sync_runs ORDER BY created_at DESC LIMIT 20""").fetchall()
        sources = [] if scoped else db.execute(
            """SELECT source_id,issuer FROM department_notice_sources
               WHERE enabled AND source_kind='OFFICIAL' AND index_url IS NOT NULL ORDER BY issuer"""
        ).fetchall()
    return {"notices":notices,"runs":runs,"sources":sources,
            "department_publication_available":scoped,
            "department_publication_areas":[p.taluka_scope] if scoped and p.taluka_scope else None}


class DepartmentNotice(Contract):
    summary: NoticeSummary
    source_url: Annotated[str, Field(max_length=2048)] | None = None
    match_terms: list[ShortText] = Field(default_factory=list, max_length=12)


def require_department_publisher(principal):
    department(principal)
    require_officer_write(principal)
    if os.getenv("NIVARAN_OFFICIAL_NOTICES") != "1":
        raise HTTPException(404,"Official notices are disabled")


async def circular_bytes(file):
    body = await file.read(UPLOAD_LIMIT+1)
    if not body or len(body) > UPLOAD_LIMIT:
        raise HTTPException(413,"Select a non-empty circular up to 5 MB")
    if not body.startswith(b"%PDF-"):
        try:
            text = body.decode("utf-8")
            if "\0" in text or file.content_type not in {"text/plain","application/octet-stream"}:
                raise ValueError
        except ValueError as exc:
            raise HTTPException(415,"Select a PDF or UTF-8 text circular") from exc
    return body


@router.post("/department", status_code=201)
def submit_department_notice(request: DepartmentNotice, p: Principal):
    require_department_publisher(p)
    return publish_department_notice(request, p)


@router.delete("/department/{notice_id}")
def delete_department_notice(notice_id: UUID, p: Principal):
    require_department_publisher(p)
    with _connect() as db:
        db.execute("""SELECT s.source_id FROM department_notice_sources s
                      JOIN official_dept_notices n USING(source_id)
                      WHERE n.notice_id=%s FOR UPDATE OF s""", (notice_id,))
        notice = db.execute(
            f"""SELECT status,valid_until>now() AS current
                FROM official_dept_notices n WHERE notice_id=%s AND ({DEPARTMENT_OWNERSHIP}) FOR UPDATE""",
            (notice_id, p.department_id, p.department_id, p.taluka_scope, p.taluka_scope),
        ).fetchone()
        if not notice:
            raise HTTPException(404, "Department notice not found")
        if notice["status"] == "REVOKED":
            return {"notice_id":notice_id,"status":"REVOKED"}
        if notice["status"] != "ACTIVE" or not notice["current"]:
            raise HTTPException(409, "This notice is already inactive")
        db.execute(
            """UPDATE official_dept_notices SET status='REVOKED',auto_resolve_eligible=false
               WHERE notice_id=%s""", (notice_id,),
        )
        db.execute(
            """INSERT INTO audit_logs(actor,actor_type,actor_id,action,metadata)
               VALUES ('HUMAN_OFFICER','HUMAN_OFFICER',%s,'notice.department_revoke',%s)""",
            (p.username,Jsonb({"notice_id":str(notice_id),"department_id":p.department_id})),
        )
    invalidate_notice_cache()
    return {"notice_id":notice_id,"status":"REVOKED"}


@router.post("/department/upload", status_code=201)
async def upload_department_notice(p: Principal, notice: str = Form(...), file: UploadFile = File(...)):
    require_department_publisher(p)
    try:
        request = DepartmentNotice.model_validate_json(notice)
    except ValidationError as exc:
        raise HTTPException(422, "Check the department notice fields.") from exc
    body = await circular_bytes(file)
    from starlette.concurrency import run_in_threadpool

    return await run_in_threadpool(publish_department_notice, request, p, body)


def publish_department_notice(request, p, body=None):
    url = (request.source_url or "").strip() or None
    if url and not official_url(url):
        raise HTTPException(422, "Use a registered official HTTPS notice link.")
    summary = request.summary
    terms = list(dict.fromkeys(
        re.sub(r"[^\w\u0900-\u097f]+", " ", term.lower()).strip() for term in request.match_terms
    ))
    if any(len(term.split()) < 2 or len(term) > 100 for term in terms):
        raise HTTPException(422, "Enter specific phrases of two or more words that identify this notice.")
    digest = sha256(repr((summary.model_dump(mode="json"), terms)).encode() + (body or b"")).hexdigest()
    key = f"department:{p.department_id}:{url or digest}"
    with _connect() as db:
        if not url:
            # This source stays out of the collector. Agent 1 checks publication provenance.
            db.execute(
                """INSERT INTO department_notice_sources
                   (source_id,issuer,department_ids,enabled,source_kind)
                   VALUES ('department-publication','Department publication','{}',false,'UPLOAD')
                   ON CONFLICT (source_id) DO NOTHING"""
            )
        source = db.execute(
            """SELECT *, department_ids AS allowed_departments,taluka_ids AS allowed_talukas
               FROM department_notice_sources s WHERE source_kind='OFFICIAL' AND enabled
               AND department_ids @> ARRAY[%s]::text[] AND allowed_hosts @> ARRAY[%s]::text[]
               AND (cardinality(taluka_ids)=0 OR taluka_ids @> %s::text[])
               ORDER BY EXISTS (SELECT 1 FROM official_dept_notices n
                                WHERE n.source_id=s.source_id AND n.item_key=%s) DESC,
                        allow_auto_resolution DESC,source_id LIMIT 1 FOR UPDATE OF s""",
            (p.department_id,urlsplit(url).hostname,summary.taluka_scope,key),
        ).fetchone() if url else db.execute(
            """SELECT *, department_ids AS allowed_departments,taluka_ids AS allowed_talukas
               FROM department_notice_sources
               WHERE source_id='department-publication' AND NOT enabled AND source_kind='UPLOAD'
               FOR UPDATE"""
        ).fetchone()
        if not source:
            raise HTTPException(422, "Use a registered official link for your department and area, or leave the link blank.")
        start, end = notice_scope(db, summary, source, department_id=p.department_id,
                                  taluka_id=p.taluka_scope, department_publication=not url)
        latest = db.execute(
            """SELECT notice_id,status,content_sha256,revision,auto_resolve_eligible FROM official_dept_notices
               WHERE source_id=%s AND item_key=%s ORDER BY revision DESC LIMIT 1""", (source["source_id"],key),
        ).fetchone()
        if latest and latest["content_sha256"] == digest and latest["status"] != "PENDING_REVIEW":
            return {key: latest[key] for key in ("notice_id", "status", "auto_resolve_eligible")}
        run = db.execute(
            """INSERT INTO notice_sync_runs(trigger,requested_by,status,started_at,finished_at,upload_title,upload_body)
               VALUES ('UPLOAD',%s,'COMPLETE',now(),now(),%s,%s) RETURNING run_id""",
            (p.username,scrub_text(summary.title),body),
        ).fetchone()
        authority = source["allow_auto_resolution"] if url else (
            p.department_id == "D005" and summary.notice_type == "OUTAGE_NOTICE"
        )
        eligible = bool(authority and summary.citizen_next_steps
                        and summary.notice_type != "FRAUD_ALERT"
                        and not ADVISORY_DEPARTMENTS.intersection(summary.department_ids)
                        and not LOCKED_CATEGORIES.intersection(summary.category_ids))
        db.execute(
            """UPDATE official_dept_notices SET status='SUPERSEDED',auto_resolve_eligible=false
               WHERE source_id=%s AND item_key=%s AND status IN ('ACTIVE','PENDING_REVIEW')""",
            (source["source_id"],key),
        )
        published = db.execute(
            """INSERT INTO official_dept_notices
               (source_id,item_key,revision,run_id,content_sha256,source_url,title,notice_type,summary_en,
                citizen_next_steps,department_ids,category_ids,taluka_scope,effective_from,valid_until,match_terms,
                auto_resolve_eligible,status,reviewed_by,review_note)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'ACTIVE',%s,'Published by owning department')
               RETURNING notice_id,status,auto_resolve_eligible""",
            (source["source_id"],key,latest["revision"]+1 if latest else 1,run["run_id"],digest,url,
             scrub_text(summary.title),summary.notice_type,scrub_text(summary.summary_en),
             [scrub_text(step) for step in summary.citizen_next_steps],summary.department_ids,
             summary.category_ids,summary.taluka_scope,start,end,terms,eligible,p.username),
        ).fetchone()
        db.execute(
            """INSERT INTO audit_logs(actor,actor_type,actor_id,action,metadata)
               VALUES ('HUMAN_OFFICER','HUMAN_OFFICER',%s,'notice.department_publish',%s)""",
            (p.username,Jsonb({"notice_id":str(published["notice_id"]),"department_id":p.department_id,
                              "auto_resolve_eligible":eligible})),
        )
    invalidate_notice_cache()
    return published


class SourceSync(Contract):
    source_id: ShortText


@router.post("/sync",status_code=202)
def request_sync(p: Principal, request: SourceSync | None = None):
    access(p,write=True)
    with _connect() as db:
        db.execute("SELECT pg_advisory_xact_lock(481602)")
        source_id = request.source_id if request else None
        if source_id and not db.execute(
            """SELECT 1 FROM department_notice_sources WHERE source_id=%s AND enabled
               AND source_kind='OFFICIAL' AND index_url IS NOT NULL""",(source_id,),
        ).fetchone():
            raise HTTPException(422,"Select an enabled official notice feed")
        pending=db.execute("""SELECT run_id,status FROM notice_sync_runs WHERE trigger='MANUAL'
                              AND status IN ('QUEUED','RUNNING') AND requested_source_id IS NOT DISTINCT FROM %s
                              ORDER BY created_at LIMIT 1""",(source_id,)).fetchone()
        return pending or queue(db,"MANUAL",p,source_id=source_id)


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
    body = await circular_bytes(file)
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
        row=db.execute("""SELECT n.*,s.enabled,s.source_kind,s.allow_auto_resolution,s.allowed_hosts,s.department_ids AS allowed_departments,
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
            if not data:
                raise HTTPException(422, "Enter a complete notice summary")
            start, end = notice_scope(db, data, row)
            if row["match_terms"] and (set(data.department_ids) != set(row["department_ids"])
                    or set(data.taluka_scope) != set(row["taluka_scope"])):
                raise HTTPException(422, "Ask the publishing department to submit a revision to change its scope.")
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
    invalidate_notice_cache()
    return {"notice_id":notice_id,"status":state}
