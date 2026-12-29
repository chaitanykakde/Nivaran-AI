"""Read incident recurrence and department load using the existing vector space."""
from concurrent.futures import ThreadPoolExecutor

from psycopg.rows import dict_row

from nivaran_db.conn import connect

_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="incident-metrics")


def _query(sql, params):
    with connect() as db:
        db.row_factory = dict_row
        return db.execute(sql, params).fetchone()


def start_metrics(category, taluka, department, vector, version):
    recurrence = _POOL.submit(_query, """
        SELECT count(*) AS recurrence_count FROM incidents i
        WHERE i.category_id=%s AND i.taluka_id=%s AND NOT i.is_private_isolated
          AND i.status IN ('RESOLVED','CLOSED') AND i.resolved_at>=now()-interval '90 days'
          AND i.resolved_at<=now() AND %s::vector IS NOT NULL
          AND i.centroid_embedding <=> %s::vector <= .16
          AND EXISTS (SELECT 1 FROM grievances g WHERE g.incident_id=i.incident_id AND g.embedding_version=%s)
          AND NOT EXISTS (SELECT 1 FROM grievances g WHERE g.incident_id=i.incident_id
             AND (g.sensitive OR g.identity_hiding OR g.precedent_excluded
                  OR (g.embedding IS NOT NULL AND g.embedding_version IS DISTINCT FROM %s)))
        """, (category,taluka,vector,vector,version,version))
    workload = _POOL.submit(_query, """
        SELECT (SELECT count(*) FROM incident_work_orders w JOIN incidents i USING(incident_id)
                WHERE w.department_id=%s AND w.work_round=i.work_round
                  AND w.status IN ('ASSIGNED','IN_PROGRESS','PARTIALLY_RESOLVED','PENDING_VERIFICATION','REVISION_REQUESTED'))
                  AS open_work_orders,
               count(*) AS historical_sample_count,
               avg(extract(epoch FROM resolved_at-created_at)/86400)::float AS historical_mean_days
        FROM incidents WHERE department_id=%s AND NOT is_private_isolated
          AND status IN ('RESOLVED','CLOSED') AND resolved_at>created_at
        """, (department,department))
    return recurrence, workload


def cited_recurrence(category, taluka, vector, version, locality):
    """Distinct older incidents at the same recorded place; never a report count."""
    with connect() as db:
        db.row_factory=dict_row
        rows=db.execute("""SELECT i.incident_code,i.created_at,i.resolved_at,
                            min(g.broad_location_locality) AS locality,
                            (1-(i.centroid_embedding <=> %s::vector))::float AS similarity
                         FROM incidents i JOIN grievances g USING(incident_id)
                         JOIN category_master c ON c.category_id=g.category_id
                         WHERE i.category_id=%s AND i.taluka_id=%s AND NOT i.is_private_isolated
                           AND i.status IN ('RESOLVED','CLOSED') AND i.resolved_at<=now()
                           AND i.resolved_at>=now()-interval '90 days'
                           AND i.created_at<now()-interval '7 days'
                           AND i.centroid_embedding <=> %s::vector <= .16
                           AND g.embedding_version=%s AND NOT (g.sensitive OR g.identity_hiding OR c.sensitive OR c.identity_hiding OR g.precedent_excluded)
                           AND %s::text IS NOT NULL AND length(trim(%s))>3
                           AND lower(trim(g.broad_location_locality))=lower(trim(%s))
                           AND NOT EXISTS (SELECT 1 FROM grievances m WHERE m.incident_id=i.incident_id AND
                               (m.sensitive OR m.identity_hiding OR m.precedent_excluded))
                         GROUP BY i.incident_id ORDER BY i.created_at DESC LIMIT 20""",
                        (vector,category,taluka,vector,version,locality,locality,locality)).fetchall()
        return {'recurrence_count':len(rows),'recurrence_evidence':rows,
                'recurrence_uncertainty':'Separate incidents at the same recorded place suggest recurrence; they do not establish a root cause.'}
