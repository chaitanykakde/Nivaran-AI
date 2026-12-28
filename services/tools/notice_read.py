"""Bounded database-only notice projection shared by enrichment and the Planner."""
from threading import Lock
from time import monotonic

from nivaran_db.conn import connect
from psycopg.rows import dict_row

_NOTICE_SQL = """
SELECT n.notice_id::text AS notice_id,n.revision,n.title,n.summary_en,n.notice_type,
       n.citizen_next_steps,n.source_url,n.auto_resolve_eligible
FROM official_dept_notices n JOIN department_notice_sources s USING(source_id)
WHERE s.enabled AND n.status='ACTIVE' AND n.effective_from<=now() AND n.valid_until>now()
  AND NOT EXISTS (SELECT 1 FROM official_dept_notices next
                  WHERE next.source_id=n.source_id AND next.item_key=n.item_key
                    AND next.revision>n.revision AND next.status IN ('PENDING_REVIEW','NEEDS_MANUAL_SUMMARY','REVOKED'))
  AND n.department_ids @> ARRAY[%s]::text[] AND n.category_ids @> ARRAY[%s]::text[]
  AND n.taluka_scope && ARRAY[%s,'ALL']::text[]
ORDER BY (n.taluka_scope @> ARRAY[%s]::text[]) DESC,n.effective_from DESC,n.notice_id
LIMIT 3
"""
_CACHE = {}
_LOCK = Lock()
TTL_SECONDS = 15


def read_official_notices(department, category, taluka):
    if not department or not category or not taluka:
        return []
    key = (department, category, taluka)
    now = monotonic()
    with _LOCK:
        cached = _CACHE.get(key)
        if cached and cached[0] > now:
            return cached[1]
    try:
        with connect() as db:
            db.row_factory = dict_row
            db.execute("SET LOCAL statement_timeout='150ms'")
            rows = db.execute(_NOTICE_SQL, (*key, taluka)).fetchall()
    except Exception:
        return []
    with _LOCK:
        if len(_CACHE) >= 512:
            _CACHE.clear()
        _CACHE[key] = (now+TTL_SECONDS, rows)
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
