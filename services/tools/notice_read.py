"""Bounded database-only notice projection for the Planner."""
from datetime import datetime, timezone
import re
from threading import Lock
from time import monotonic

from nivaran_db.conn import connect
from psycopg.rows import dict_row

NOTICE_TOPIC_MATCH = """
(cardinality(n.match_terms)=0 OR EXISTS (
    SELECT 1 FROM unnest(n.match_terms) AS term
    WHERE strpos(' ' || regexp_replace(lower(%s), '[[:space:][:punct:]]+', ' ', 'g') || ' ',
                 ' ' || term || ' ') > 0
))
"""

OFFICER_OUTAGE_AUTHORITY = """
(s.source_id='department-publication' AND s.source_kind='UPLOAD'
 AND n.source_url IS NULL AND n.notice_type='OUTAGE_NOTICE'
 AND n.department_ids=ARRAY['D005']::text[] AND cardinality(n.citizen_next_steps)>0
 AND starts_with(n.item_key,'department:D005:') AND n.review_note='Published by owning department'
 AND EXISTS (SELECT 1 FROM audit_logs a WHERE a.action='notice.department_publish'
     AND a.actor_type='HUMAN_OFFICER' AND a.actor_id=n.reviewed_by
     AND a.metadata @> jsonb_build_object('notice_id',n.notice_id::text,'department_id','D005')))
"""

_SCHEDULED = re.compile(
    r"\b(?:schedul\w*|planned|announced|planned maintenance|power[ -]?cut timetable)\b"
    r"|नियोजित|निर्धारित|पूर्वनियोजित|वेळापत्रक", re.I,
)
_OUTAGE_QUESTION = re.compile(
    r"\b(?:when|what time|how long|timings?|hours?|timetable|schedule)\b|कब|कधी|किती वाजता|किस समय|कितने बजे", re.I,
)
_POWER_RETURN = re.compile(
    r"\b(?:power|electricity|supply)\b.{0,28}\b(?:return|come back|be restored|resume)\b"
    r"|(?:बिजली|वीज|विजेचा पुरवठा).{0,28}(?:आएगी|आयेगी|येईल|सुरू)", re.I,
)
ONGOING_POWER_FAULT = re.compile(
    r"\b(?:still|overdue|past (?:the |its )?(?:scheduled|announced)|(?:off|out|down)\s+(?:since|for)"
    r"|(?:fix|repair|restore) (?:the |our |my )?(?:electricity|power|supply))\b"
    r"|अभी तक|अजून|आतापर्यंत|तक्रार दुरुस्त|बिजली ठीक", re.I,
)


def scheduled_outage_enquiry(text):
    return bool(
        _OUTAGE_QUESTION.search(text)
        and (_SCHEDULED.search(text) or _POWER_RETURN.search(text))
        and not ONGOING_POWER_FAULT.search(text)
    )


_NOTICE_SQL = f"""
SELECT n.notice_id::text AS notice_id,n.revision,n.title,n.summary_en,n.notice_type,
       n.citizen_next_steps,n.source_url,
       (n.auto_resolve_eligible OR {OFFICER_OUTAGE_AUTHORITY}) AS auto_resolve_eligible,
       n.effective_from,n.valid_until
FROM official_dept_notices n JOIN department_notice_sources s USING(source_id)
WHERE n.status='ACTIVE' AND n.effective_from<=now() AND n.valid_until>now()
  AND NOT EXISTS (SELECT 1 FROM official_dept_notices next
                  WHERE next.source_id=n.source_id AND next.item_key=n.item_key
                    AND next.revision>n.revision AND next.status IN ('PENDING_REVIEW','NEEDS_MANUAL_SUMMARY','REVOKED'))
  AND n.department_ids @> ARRAY[%s]::text[]
  AND n.taluka_scope && ARRAY[%s,'ALL']::text[]
  AND ((s.enabled AND {NOTICE_TOPIC_MATCH}) OR (%s AND {OFFICER_OUTAGE_AUTHORITY}))
ORDER BY auto_resolve_eligible DESC,(cardinality(n.match_terms)>0) DESC,
         (n.taluka_scope @> ARRAY[%s]::text[]) DESC,n.effective_from DESC,n.notice_id
LIMIT 3
"""
_CACHE = {}
_LOCK = Lock()
TTL_SECONDS = 15


def invalidate_notice_cache():
    with _LOCK:
        _CACHE.clear()


def read_official_notices(department, category, taluka, question="", *, fresh=False):
    if not department or not category or not taluka:
        return []
    key = (department, category, taluka, question)
    now = monotonic()
    with _LOCK:
        cached = _CACHE.get(key)
        if not fresh and cached and cached[0] > now:
            return cached[1]
    try:
        with connect() as db:
            db.row_factory = dict_row
            db.execute("SET LOCAL statement_timeout='150ms'")
            rows = db.execute(_NOTICE_SQL, (department, taluka, question, scheduled_outage_enquiry(question), taluka)).fetchall()
    except Exception:
        return []
    if fresh:
        return rows
    deadline = min((row["valid_until"] for row in rows), default=None)
    lifetime = min(TTL_SECONDS, (deadline - datetime.now(timezone.utc)).total_seconds()) if deadline else TTL_SECONDS
    with _LOCK:
        if len(_CACHE) >= 512:
            _CACHE.clear()
        _CACHE[key] = (now+lifetime, rows)
    return rows


def verified_citations(db, grievance_id):
    row = db.execute(
        """SELECT r.citations FROM official_notice_resolutions r
           JOIN grievances g USING(grievance_id) JOIN incidents i ON i.incident_id=g.incident_id
           WHERE g.grievance_id=%s AND r.incident_id=i.incident_id AND r.work_round=i.work_round
             AND g.status IN ('RESOLVED_PENDING_ACK','CLOSED') AND NOT g.sensitive AND NOT g.identity_hiding""",
        (grievance_id,),
    ).fetchone()
    return [] if not row else row["citations"]
