"""Evidence requirements for pending incident work."""


def before_photos(db, incident_id, order=None):
    # Citizen attachments belong to a grievance, not an individual task. For a
    # joint order pair them with the recorded primary department of that grievance.
    department = order["department_id"] if order and order.get("joint_work_order_id") else None
    order_start = (order.get("work_order_created_at") or order.get("created_at")) if order else None
    return db.execute(
        """SELECT a.* FROM grievance_attachments a JOIN grievances g USING(grievance_id)
           JOIN category_master c ON c.category_id=g.category_id
           WHERE g.incident_id=%s AND NOT g.is_historical AND a.kind='citizen'
             AND (%s::timestamptz IS NULL OR g.submitted_at<=%s)
             AND (%s::text IS NULL OR COALESCE(
                 NULLIF(g.ext_metadata->'policy_decision'->>'department_id','D020'),
                 NULLIF(g.responsible_department_id,'D020'), c.responsible_department_id)=%s)
           ORDER BY a.uploaded_at DESC,a.id""",
        (incident_id, order_start, order_start, department, department),
    ).fetchall()


def proof_context(db, incident_id, order=None):
    dispute = db.execute(
        """SELECT max(disputed_at) AS disputed_at FROM grievances
           WHERE incident_id=%s AND NOT is_historical""", (incident_id,),
    ).fetchone()["disputed_at"]
    return {"disputed_at": dispute, "has_before": bool(before_photos(db, incident_id, order))}


def requires_proof(context):
    return bool(context["has_before"] or context["disputed_at"])


def verification_brief(db, incident_id, work_round):
    return db.execute(
        """SELECT brief_version,verification_brief FROM incident_agent_memory
           WHERE incident_id=%s AND work_round=%s AND verification_brief IS NOT NULL
           ORDER BY brief_version DESC LIMIT 1""", (incident_id, work_round),
    ).fetchone()


def next_brief_version(db, incident_id, work_round):
    """Call with the parent incident locked, including after plans without a brief."""
    return db.execute(
        """SELECT coalesce(max(brief_version),0)+1 AS version FROM incident_agent_memory
           WHERE incident_id=%s AND work_round=%s""", (incident_id, work_round),
    ).fetchone()["version"]


def available_proof(db, order_id, disputed_at):
    return db.execute(
        """SELECT a.id,a.image_sha256,a.normalized_pixel_sha256
           FROM grievance_attachments a
           WHERE a.work_order_id=%s AND a.kind='resolution_proof'
             AND (%s::timestamptz IS NULL OR a.uploaded_at>%s)
             AND NOT EXISTS (
                 SELECT 1 FROM work_order_submissions s WHERE s.work_order_id=a.work_order_id
                 AND s.judge_verdict->>'verdict'='REVISION_REQUESTED'
                 AND s.created_at>=a.uploaded_at
             )
           ORDER BY a.uploaded_at DESC,a.id DESC LIMIT 3""",
        (order_id, disputed_at, disputed_at),
    ).fetchall()
