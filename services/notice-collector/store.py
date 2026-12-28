"""Collector-owned versioning, validation and publication."""
from dataclasses import dataclass
import json
from datetime import datetime, timezone
from hashlib import sha256
from unicodedata import decimal

from nivaran_contracts.notices import ADVISORY_DEPARTMENTS, LOCKED_CATEGORIES, NoticeSummary, official_url


@dataclass(frozen=True)
class Document:
    key: str
    url: str | None
    body: bytes
    mime: str
    title: str


def publishable(db, source, summary):
    if not (summary.notice_type and summary.summary_en and summary.department_ids
            and summary.category_ids and summary.taluka_scope and all(summary.window())):
        return False
    departments = set(summary.department_ids)
    if source["source_kind"] != "UPLOAD" and not departments <= set(source["department_ids"]):
        return False
    scope = set(summary.taluka_scope)
    if source["taluka_ids"] and not scope <= set(source["taluka_ids"]):
        return False
    if "ALL" in scope and len(scope) != 1:
        return False
    catalog = db.execute(
        "SELECT category_id,responsible_department_id FROM category_master WHERE category_id=ANY(%s)",
        (summary.category_ids,),
    ).fetchall()
    return (len(catalog) == len(set(summary.category_ids))
            and all(row["responsible_department_id"] in departments for row in catalog))


def grounded_dates(text, summary):
    if not summary.effective_from or not summary.valid_until:
        return False
    normalized = "".join(str(decimal(char, char)) for char in text)
    return all(any(value in normalized for value in (day.isoformat(), day.strftime("%d/%m/%Y"), day.strftime("%d-%m-%Y")))
               for day in (summary.effective_from, summary.valid_until))


def collect_document(db, run_id, source, document, fixture=None, *, manual_only=False):
    # Serialize retries for this source, including concurrent manual and daily runs.
    db.execute("SELECT source_id FROM department_notice_sources WHERE source_id=%s FOR UPDATE", (source["source_id"],))
    digest = sha256(document.body).hexdigest()
    latest = db.execute(
        """SELECT revision,content_sha256 FROM official_dept_notices WHERE source_id=%s AND item_key=%s
           ORDER BY revision DESC LIMIT 1""",(source["source_id"],document.key),
    ).fetchone()
    if latest and latest["content_sha256"] == digest:
        return "unchanged", None
    # Same content mirrored by the same issuer needs only one published copy.
    seen = db.execute(
        """SELECT 1 FROM official_dept_notices WHERE source_id=%s AND content_sha256=%s AND item_key<>%s
           AND status NOT IN ('SUPERSEDED','EXPIRED','REVOKED','REJECTED') LIMIT 1""",
        (source["source_id"], digest, document.key),
    ).fetchone()
    if seen:
        return "unchanged", None

    text = document.body.decode("utf-8", errors="replace") if fixture else ""
    summary = NoticeSummary.model_validate(fixture) if fixture and not manual_only else None
    is_pdf = document.mime == "application/pdf"
    verified_url = (document.url if document.url and official_url(document.url)
                    and source["source_kind"] in {"OFFICIAL","FIXTURE"} else None)
    start, end = summary.window() if summary else (None, None)
    eligible = False
    if not summary:
        status = "NEEDS_MANUAL_SUMMARY"
    elif not summary.is_citizen_relevant:
        status = "IGNORED"
    elif end and end <= datetime.now(timezone.utc):
        status = "EXPIRED"
    elif (not is_pdf and source["auto_publish"] and verified_url and summary.confidence >= .90
          and publishable(db, source, summary) and grounded_dates(text, summary)):
        status = "ACTIVE"
        eligible = bool(source["allow_auto_resolution"] and summary.auto_resolve_eligible
                        and summary.citizen_next_steps and summary.notice_type != "FRAUD_ALERT"
                        and not ADVISORY_DEPARTMENTS.intersection(summary.department_ids)
                        and not LOCKED_CATEGORIES.intersection(summary.category_ids))
    else:
        status = "PENDING_REVIEW"
    if status == "ACTIVE":
        db.execute(
            """UPDATE official_dept_notices SET status='SUPERSEDED',auto_resolve_eligible=false
               WHERE source_id=%s AND item_key=%s AND status='ACTIVE'""",(source["source_id"],document.key),
        )
    db.execute(
        """INSERT INTO official_dept_notices(source_id,item_key,revision,run_id,content_sha256,text_sha256,
               source_url,title,notice_type,summary_en,citizen_next_steps,department_ids,category_ids,taluka_scope,
               effective_from,valid_until,auto_resolve_eligible,confidence,status)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (source["source_id"], document.key, latest["revision"]+1 if latest else 1, run_id, digest,
         sha256(text.encode()).hexdigest() if text else None, verified_url, summary.title if summary else document.title,
         summary.notice_type if summary else None, summary.summary_en if summary else None,
         summary.citizen_next_steps if summary else [], summary.department_ids if summary else source["department_ids"],
         summary.category_ids if summary else [], summary.taluka_scope if summary else [],
         start, end, eligible, summary.confidence if summary else None, status),
    )
    return status.lower(), None



def store_research(db, run_id, source, notice):
    """Store model-grounded evidence for review, preserving existing approved revisions."""
    summary = notice.summary
    key = notice.source_url
    evidence = json.dumps({"summary":summary.model_dump(mode="json"),"excerpt":notice.source_excerpt},
                          ensure_ascii=False,sort_keys=True)
    digest = sha256(evidence.encode()).hexdigest()
    db.execute("SELECT source_id FROM department_notice_sources WHERE source_id=%s FOR UPDATE",(source["source_id"],))
    latest = db.execute("""SELECT revision,content_sha256 FROM official_dept_notices
                          WHERE source_id=%s AND item_key=%s ORDER BY revision DESC LIMIT 1""",
                        (source["source_id"],key)).fetchone()
    if latest and latest["content_sha256"] == digest:
        return "unchanged"
    start,end = summary.window()
    db.execute("""INSERT INTO official_dept_notices(source_id,item_key,revision,run_id,content_sha256,text_sha256,
                  source_url,title,notice_type,summary_en,citizen_next_steps,department_ids,category_ids,taluka_scope,
                  effective_from,valid_until,auto_resolve_eligible,confidence,status)
                  VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,false,%s,'PENDING_REVIEW')""",
               (source["source_id"],key,latest["revision"]+1 if latest else 1,run_id,digest,
                sha256(notice.source_excerpt.encode()).hexdigest(),key,summary.title,summary.notice_type,
                summary.summary_en,summary.citizen_next_steps,summary.department_ids,summary.category_ids,
                summary.taluka_scope,start,end,summary.confidence))
    return "pending_review"
