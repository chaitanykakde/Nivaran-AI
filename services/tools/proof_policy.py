"""Derive the repair evidence requirement from the current incident members."""


def proof_context(db, incident_id):
    context = db.execute(
        """SELECT max(g.disputed_at) AS disputed_at,
                  COALESCE(bool_or(EXISTS (
                      SELECT 1 FROM grievance_attachments a
                      WHERE a.grievance_id=g.grievance_id AND a.kind='citizen'
                  )), false) AS has_before
           FROM grievances g WHERE g.incident_id=%s AND NOT g.is_historical""",
        (incident_id,),
    ).fetchone()
    from nivaran_catalog.live_policy import enabled, current
    if enabled():
        engine = current(db,lock=True)
        if engine:
            row = db.execute("""SELECT bool_or(ext_metadata->'policy_decision'->>'evidence_mode'='before_after') paired,
                             bool_and(ext_metadata->'policy_decision'->>'evidence_mode'='officer_note') documented
                             FROM grievances WHERE incident_id=%s AND NOT is_historical""",(incident_id,)).fetchone()
            context = dict(context)
            context["evidence_mode"] = "before_after" if row["paired"] else "officer_note" if row["documented"] else "original"
    return context


def requires_proof(context):
    if context.get("evidence_mode") == "before_after":
        return True
    if context.get("evidence_mode") == "officer_note":
        return bool(context["disputed_at"])
    return bool(context["has_before"] or context["disputed_at"])


def requires_visual_checklist(brief, department_id):
    if not brief or not brief.get("requires_visual_proof"):
        return False
    return any(item["evidence_kind"] == "VISUAL"
               for item in brief["department_checklists"].get(department_id, []))


def verification_brief(db, incident_id, work_round):
    return db.execute(
        """SELECT brief_version,verification_brief FROM incident_agent_memory
           WHERE incident_id=%s AND work_round=%s AND verification_brief IS NOT NULL
           ORDER BY brief_version DESC LIMIT 1""", (incident_id, work_round),
    ).fetchone()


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
