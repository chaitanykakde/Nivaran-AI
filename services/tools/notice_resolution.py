"""Revalidate notice evidence and apply an informational resolution atomically."""
import re

from psycopg.types.json import Jsonb

from services.tools.notice_read import NOTICE_TOPIC_MATCH, OFFICER_OUTAGE_AUTHORITY, scheduled_outage_enquiry

from nivaran_contracts.notices import ADVISORY_DEPARTMENTS, LOCKED_CATEGORIES, VerifiedNotice, official_url

_INFORMATION = re.compile(
    r"\b(?:when|what|where|how|schedule|timetable|rules?|information|enquiry|inquiry|e-?kyc|clarif\w*)\b"
    r"|\b(?:asking for|requests?|seeks?|needs?)\s+(?:\w+\s+){0,5}(?:hours|timings?)\b"
    r"|कब|कहाँ|क्या|कैसे|समय|कधी|कुठे|कसे|वेळ|वेळापत्रक", re.I,
)
_PHYSICAL = re.compile(
    r"\b(?:burst|leak\w*|broken pipe|repair\w*|flood\w*|collapse\w*|no water|still|overdue|past the|longer than)\b"
    r"|\b(?:exposed|live|dangling|fallen|sparking)\s+(?:(?:electric|electrical|power)\s+)?(?:wires?|cables?|lines?)\b"
    r"|\b(?:offline|out|off|down|unavailable)\s+(?:since|for)\b"
    r"|गळती|गळत|फुट|फट|टूट|रिसाव|लीक|अजून|अभी तक", re.I,
)


def resolve_notice(db, incident, action, confidence, context):
    """Return an explicit disposition. The caller owns the transaction and audit."""
    from domain.incident_desk import add_orders
    from services.tools.incident_actions import AGENT, close, handoff
    from nivaran_catalog.safety_tripwire import alleges_misconduct

    iid = incident["incident_id"]
    if incident["status"] not in {"OPEN","IN_REVIEW"} or incident["routing_lane"] != "AI_LANE":
        return "ALREADY_PROCESSED"
    members = db.execute(
        """SELECT g.*,c.auto_resolution_allowed,c.sensitive AS catalog_sensitive,c.identity_hiding AS catalog_hidden
           FROM grievances g JOIN category_master c USING(category_id)
           WHERE g.incident_id=%s AND NOT g.is_historical ORDER BY g.grievance_id FOR UPDATE OF g""",
        (iid,),
    ).fetchall()

    def review(reason):
        handoff(db, iid, reason)
        return reason

    if (len(members) != 1 or incident["is_private_isolated"] or incident["ai_taken_over_at"]
        or db.execute("""SELECT 1 FROM incident_work_orders WHERE incident_id=%s AND work_round=%s
                         AND status NOT IN ('RETURNED','WAIVED')""",(iid,incident["work_round"])).fetchone()):
        return review("NOTICE_REQUIRES_HUMAN_REVIEW")
    case = members[0]
    message = case.get("complaint_text") or case.get("scrubbed_summary") or ""
    if (case["category_id"] in LOCKED_CATEGORIES or case["responsible_department_id"] in ADVISORY_DEPARTMENTS
        or case["sensitive"] or case["identity_hiding"] or case["catalog_sensitive"] or case["catalog_hidden"]
        or case["disputed_at"] or case["dispute_count"] or case["is_compound"]
        or (case["ext_metadata"] or {}).get("misconduct") or alleges_misconduct(message)):
        return review("NOTICE_REQUIRES_HUMAN_REVIEW")
    if _PHYSICAL.search(message):
        if case["category_id"] == "C003" and case["responsible_department_id"] == "D002" and case["taluka_id"]:
            add_orders(db,incident,AGENT,["D002"],
                       "Inspect the reported water pipeline fault at the recorded location and document field work.",
                       False,automated=True)
            return "PHYSICAL_WATER_DISPATCHED"
        return review("NOTICE_PHYSICAL_WORK_REQUIRED")
    if (confidence < .90 or case["intake_confidence"] != "HIGH" or not case["auto_resolution_allowed"]
        or case["context_health"] not in {"OK","NOVEL_CASE"} or case["needs_location_triage"]
        or not case["taluka_id"] or not _INFORMATION.search(message)
        or re.search(r"\b(?:rejected|denied|not eligible|eligibility decision)\b",message,re.I)):
        return review("NOTICE_INFORMATIONAL_POLICY_REQUIRED")
    revisions = {item["notice_id"]: item["revision"] for item in context.get("official_notices",[])}
    ids = [str(notice_id) for notice_id in action.notice_ids]
    rows = db.execute(
        f"""SELECT n.*,s.source_kind,s.allow_auto_resolution,s.allowed_hosts,
                   {OFFICER_OUTAGE_AUTHORITY} AS officer_outage_authority
           FROM official_dept_notices n JOIN department_notice_sources s USING(source_id)
           WHERE n.status='ACTIVE' AND n.effective_from<=clock_timestamp()
             AND n.valid_until>clock_timestamp() AND n.department_ids @> ARRAY[%s]::text[]
             AND n.taluka_scope && ARRAY[%s,'ALL']::text[]
             AND NOT EXISTS (SELECT 1 FROM official_dept_notices next
                             WHERE next.source_id=n.source_id AND next.item_key=n.item_key
                               AND next.revision>n.revision AND next.status IN ('PENDING_REVIEW','NEEDS_MANUAL_SUMMARY','REVOKED'))
             AND ((s.enabled AND s.allow_auto_resolution AND n.auto_resolve_eligible AND {NOTICE_TOPIC_MATCH})
                  OR (%s AND {OFFICER_OUTAGE_AUTHORITY}))
           ORDER BY n.notice_id FOR SHARE OF n,s""",
        (case["responsible_department_id"],case["taluka_id"],message,scheduled_outage_enquiry(message)),
    ).fetchall()
    selected = [row for row in rows if str(row["notice_id"]) in ids]
    from urllib.parse import urlsplit
    if len(selected) != len(ids) or any(
        row["revision"] != revisions.get(str(row["notice_id"])) or row["notice_type"] == "FRAUD_ALERT"
        or ADVISORY_DEPARTMENTS.intersection(row["department_ids"])
        or LOCKED_CATEGORIES.intersection(row["category_ids"])
        or (not row["officer_outage_authority"] and (
            not row["source_url"] or not official_url(row["source_url"])
            or urlsplit(row["source_url"]).hostname not in row["allowed_hosts"]))
        for row in selected
    ):
        return review("NOTICE_EVIDENCE_UNAVAILABLE")
    if len({(row["summary_en"],tuple(row["citizen_next_steps"])) for row in rows}) != 1:
        return review("NOTICE_EVIDENCE_CONFLICT")
    citations = [VerifiedNotice.model_validate({key:row[key] for key in VerifiedNotice.model_fields})
                 .model_dump(mode="json") for row in selected]
    db.execute(
        """INSERT INTO official_notice_resolutions(grievance_id,incident_id,work_round,citations)
           VALUES (%s,%s,%s,%s)""",(case["grievance_id"],iid,incident["work_round"],Jsonb(citations)),
    )

    def verify():
        record = db.execute(
            """SELECT r.citations,i.status AS incident_status,g.status AS citizen_status
               FROM official_notice_resolutions r JOIN incidents i USING(incident_id)
               JOIN grievances g ON g.grievance_id=r.grievance_id AND g.incident_id=i.incident_id
               WHERE r.grievance_id=%s AND i.incident_id=%s AND r.work_round=i.work_round""",
            (case["grievance_id"],iid),
        ).fetchone()
        if not record or record["citations"] != citations or {
            record["incident_status"],record["citizen_status"]
        } != {"RESOLVED_PENDING_ACK"}:
            raise ValueError("Official notice resolution read-back failed")

    close(db,incident,citations[0]["summary_en"],verify=verify)
    return "OFFICIAL_NOTICE_VERIFIED"
