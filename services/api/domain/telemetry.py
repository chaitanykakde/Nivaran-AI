"""Lazy projection of committed records into the public evaluator ledger.

Projection uses the configured set of published cases. Serialize writers per scope
so a newer cursor cannot be observed before an older transaction commits.
"""
import os
import re
from datetime import datetime, timedelta, timezone

from psycopg.types.json import Jsonb

from nivaran_contracts.public_explanations import approved_explanation
from nivaran_contracts.telemetry import TelemetryEvent

ACTIONS = {
    "draft.started": ("INTAKE", "Intake opened a draft."),
    "draft.clarified": ("INTAKE", "Intake evaluated the citizen's latest answer."),
    "draft.location_review_requested": ("INTAKE", "The citizen requested help locating the incident."),
    "draft.location": ("INTAKE", "Intake recorded a location update."),
    "draft.attachments.done": ("INTAKE", "The citizen completed the evidence step."),
    "draft.attachments.skipped": ("INTAKE", "The citizen skipped optional evidence."),
    "grievance.committed": ("INTAKE", "The citizen confirmed the filing."),
    "comp2.enriched": ("ENRICHMENT", "Enrichment checked historical cases and incident grouping."),
    "comp3.routed": ("POLICY", "The policy gate chose a handling lane."),
    "comp3.dispute_requeue": ("POLICY", "The disputed case returned to routing."),
    "planner.apply": ("PLANNER", "The Planner recorded a decision."),
    "planner.degraded": ("PLANNER", "The Planner requires officer review."),
    "resolution.demo_directory_verified": ("OPERATIONS", "The authorized directory change passed read-back verification."),
    "officer.incident_transfer": ("PLANNER", "An Addressal Officer transferred the incident to a department for review."),
    "officer.incident_related_link": ("ENRICHMENT", "Addressal linked two related incidents after review."),
    "officer.incident_dispatch": ("PLANNER", "An Addressal Officer selected a department and issued a work order."),
    "planner.notice_resolution": ("PLANNER", "The Planner applied a verified official notice."),
    "judge.evidence_precheck": ("JUDGE", "Evidence checks requested a revised submission."),
    "judge.degraded": ("JUDGE", "Automated verification was unavailable. The work requires officer review."),
    "officer.incident_takeover": ("OPERATIONS", "An officer took ownership of the incident."),
    "officer.incident_rerun_planner": ("POLICY", "Addressal confirmed the department and queued Agent 1 again."),
    "officer.work_order_in_progress": ("OPERATIONS", "The department started work."),
    "outbox.dispatched": ("OPERATIONS", "The outbox recorded a dispatch outcome."),
    "officer.atr_proof_uploaded": ("OPERATIONS", "The department submitted proof."),
    "judge.addressal_review": ("JUDGE", "Addressal review is required before citizen confirmation."),
    "officer.incident_resolution_reopened": ("POLICY", "Addressal reopened the resolution for further work."),
    "judge.apply": ("JUDGE", "The Completion Judge recorded a decision."),
    "officer.incident_direct_resolution": ("CITIZEN", "Addressal recorded a resolution and requested citizen confirmation."),
    "officer.incident_approve_resolution": ("CITIZEN", "The resolution was approved for citizen confirmation."),
    "grievance.feedback.confirm": ("CITIZEN", "The citizen confirmed the resolution."),
    "grievance.feedback.dispute": ("CITIZEN", "The citizen disputed the resolution and reopened review."),
}
STATUS_STAGES = {
    "SUBMITTED": "INTAKE", "ENRICHED": "ENRICHMENT", "ROUTED": "POLICY",
    "OPEN": "INTAKE", "IN_REVIEW": "OPERATIONS", "WAITING_ON_DEPT": "OPERATIONS",
    "PARTIALLY_RESOLVED": "OPERATIONS", "WORK_COMPLETED": "JUDGE",
    "READY_FOR_CENTRAL_APPROVAL": "JUDGE", "RESOLVED_PENDING_ACK": "CITIZEN",
    "RESOLVED": "CITIZEN", "CLOSED": "CITIZEN", "REOPENED": "CITIZEN", "DISPUTED": "CITIZEN",
}
CHANNELS = {
    "CITIZEN_EMAIL": "EMAIL", "NOTIFY_CITIZEN": "OUTBOX", "CITIZEN_NOTIFY": "OUTBOX",
    "NOTIFY_DEPARTMENT": "OUTBOX", "DEPT_DISPATCH": "OUTBOX",
    "SLA_DEPT_REMINDER": "OUTBOX", "SLA_CENTRAL_ESCALATION": "OUTBOX",
}
# Only known machine labels can cross the public boundary.
POLICY_RULES = set("""
    ELIGIBLE_AUTO SENSITIVE IDENTITY_HIDING LOW_CONFIDENCE LOW_CONFIDENCE_FORCE_HUMAN
    SENSITIVE_FORCE_HUMAN IDENTITY_HIDING_FORCE_HUMAN FORCED_HUMAN
    PROTECTED_REVIEW POLICY_LOCK_SENSITIVE DEGRADED_VECTOR NOVEL_CASE
    CATALOG_MISSING LOCATION_TRIAGE CONFIDENCE_BELOW_THRESHOLD
    OFFICER_REQUIRED SAFETY_CRITICAL HUMAN_REVIEW DEGRADED_POLICY D020_FALLBACK
    AUTO_RESOLUTION_DISALLOWED POLICY_LOCK_IDENTITY_HIDING DISPUTE_REOPEN
    UNMAPPED_LOCATION_TRIAGE LLM_UNAVAILABLE MULTI_DEPT_COORDINATION MISCONDUCT_ALLEGATION
    HUMAN_ACTION_REQUIRED PROOF_REQUIRED HUMAN_QUEUE_ROUTED INCIDENT_POLICY_REVIEW INCIDENT_HUMAN_REVIEW INCIDENT_STAGE_INHERITED
""".split())
VERDICTS = set("""
    AI_RESOLVER AI_AUTO HUMAN_OFFICER HUMAN_REVIEW AI_ELIGIBLE HUMAN_QUEUE AI_LANE
    AWAITING_CONFIRM NEEDS_INFO PASS REVISION_REQUESTED DEGRADED_JUDGE
    open_department_work_order open_joint_work_order handoff_to_human
    auto_resolve_informational resolve_with_official_notice
""".split())
EXPLANATION_STAGES = {"INTAKE": "intake", "PLANNER": "planner", "JUDGE": "judge"}
CODE = re.compile(r"(?:GRV|INC)-\d{4}-\d{1,10}")
TRACE = re.compile(r"https://(?:us\.|eu\.)?cloud\.langfuse\.com/project/[a-zA-Z0-9]+/traces/[a-f0-9]{32}")
ROLLING_MINUTES = 15


def approved_trace(public_id):
    for entry in os.getenv("NIVARAN_TELEMETRY_PUBLIC_TRACES", "").split(","):
        case_id, _, url = entry.partition("=")
        if case_id.strip() == public_id and TRACE.fullmatch(url.strip()):
            return url.strip()
    return None


def reviewed_landmark(public_id):
    for entry in os.getenv("NIVARAN_TELEMETRY_PUBLIC_LANDMARKS", "").split(","):
        case_id, _, title = entry.partition("=")
        title = title.strip()
        if case_id.strip() == public_id and 1 <= len(title) <= 80 and all(
            char.isalpha() or char in " -." for char in title
        ):
            return title
    return None


def synthetic_ids():
    if os.getenv("NIVARAN_TELEMETRY_UNMASK_TEST_CASES") != "1":
        return set()
    return {code for value in os.getenv("NIVARAN_TELEMETRY_UNMASK_SYNTHETIC_IDS", "").split(",")
            if CODE.fullmatch(code := value.strip().upper()) and code.startswith("GRV-")}


def published_demo_cases():
    return {code for value in os.getenv("NIVARAN_PUBLIC_DEMO_CASE_IDS", "").split(",")
            if CODE.fullmatch(code := value.strip().upper()) and code.startswith("GRV-")}


def published_cases(db, *, graph=False):
    # Only the hackathon deployment opts into publishing every filed test case.
    # The same safe projection and explicit revocations apply in both modes.
    graph_demo = graph and os.getenv("NIVARAN_EVALUATOR_ALL_TEST_CASES") == "1"
    if graph_demo or os.getenv("NIVARAN_TELEMETRY_PUBLISH_ALL_TEST_CASES") == "1":
        allowed = {row["grievance_id"] for row in db.execute(
            "SELECT grievance_id FROM grievances WHERE NOT is_historical"
        ).fetchall()}
    else:
        allowed = set(published_demo_cases())
    for row in db.execute("SELECT grievance_id, revoked_at FROM telemetry_publications").fetchall():
        if row["revoked_at"] is None:
            allowed.add(row["grievance_id"])
        else:
            allowed.discard(row["grievance_id"])
    return sorted(allowed)


def public_cases(db, allowed, case_id=None):
    if not allowed:
        return []
    rows = db.execute("""
        SELECT g.grievance_id,g.draft_id,g.incident_id,g.status AS grievance_status,
               g.submitted_at,g.updated_at,g.context_health,g.precedent_ids,
               i.incident_code,i.status AS incident_status,i.sla_deadline,
               i.routing_lane,g.routing_lane AS grievance_lane,g.routing_reason_code,i.updated_at AS incident_updated_at,
               EXISTS (SELECT 1 FROM incident_work_orders w WHERE w.incident_id=i.incident_id
                       AND w.work_round=i.work_round AND w.status='PENDING_VERIFICATION') AS judge_pending,
               COALESCE(i.is_private_isolated,false) AS isolated,
               t.taluka_name,
               (g.sensitive OR g.identity_hiding OR c.sensitive OR c.identity_hiding
                OR g.anon_relay_token IS NOT NULL OR COALESCE(i.is_private_isolated,false)
                OR g.category_id IN ('C010','C017','C018','C026','C030')
                OR EXISTS (
                    SELECT 1 FROM grievances m JOIN category_master mc USING(category_id)
                    WHERE m.incident_id=g.incident_id AND
                        (m.sensitive OR m.identity_hiding OR mc.sensitive OR mc.identity_hiding
                         OR m.anon_relay_token IS NOT NULL
                         OR m.category_id IN ('C010','C017','C018','C026','C030'))
                )) AS shield,
               NOT EXISTS (SELECT 1 FROM grievances m WHERE m.incident_id=g.incident_id
                           AND (m.is_historical OR NOT (m.grievance_id=ANY(%s)))) AS whole_incident,
               a.alias
        FROM grievances g JOIN category_master c USING(category_id)
        LEFT JOIN incidents i ON i.incident_id=g.incident_id
        LEFT JOIN talukas t ON t.taluka_id=g.taluka_id
        LEFT JOIN telemetry_aliases a ON a.grievance_id=g.grievance_id
        WHERE NOT g.is_historical AND g.grievance_id=ANY(%s)
          AND (%s::text IS NULL OR i.incident_code=%s OR g.grievance_id=%s OR a.alias=%s
               OR g.incident_id IN (
                   SELECT subject.incident_id FROM grievances subject
                   LEFT JOIN telemetry_aliases subject_alias ON subject_alias.grievance_id=subject.grievance_id
                   WHERE subject.grievance_id=ANY(%s) AND (subject.grievance_id=%s OR subject_alias.alias=%s)
               ))
        ORDER BY g.submitted_at DESC,g.grievance_id DESC
    """, (allowed, allowed, case_id, case_id, case_id, case_id, allowed, case_id, case_id)).fetchall()
    unmasked = synthetic_ids()
    for row in rows:
        if row["grievance_id"] in unmasked:
            row["shield"] = False
            row["public_id"] = row["grievance_id"]
            continue
        if row["shield"] and not row["alias"]:
            row["alias"] = db.execute("""
                INSERT INTO telemetry_aliases (grievance_id) VALUES (%s)
                ON CONFLICT (grievance_id) DO UPDATE SET grievance_id=excluded.grievance_id
                RETURNING alias
            """, (row["grievance_id"],)).fetchone()["alias"]
        # Once assigned, an alias remains shielded even if source flags change.
        row["shield"] = bool(row["shield"] or row["alias"])
        row["public_id"] = row["alias"] if row["shield"] else row["grievance_id"]
    # If a previously protected alias still belongs to an incident, withhold that
    # incident from all other public projections as well.
    shielded_incidents = {r["incident_id"] for r in rows if r["shield"] and r["incident_id"]}
    for row in rows:
        row["show_incident"] = bool(row["incident_id"] and row["whole_incident"]
                                    and row["incident_id"] not in shielded_incidents)
    return rows


def workflow_status(row, *, incident_visible):
    status = row["grievance_status"]
    if not incident_visible or status in {"CLOSED", "RESOLVED", "RESOLVED_PENDING_ACK", "DISPUTED", "REOPENED"}:
        return status
    return row["incident_status"] or status


def next_actor(status, lane, *, judge_pending=False):
    if status in {"RESOLVED", "CLOSED"}:
        return None
    if status == "RESOLVED_PENDING_ACK":
        return "CITIZEN"
    if status in {"WAITING_ON_DEPT", "PARTIALLY_RESOLVED"}:
        return "JUDGE" if judge_pending else "DEPARTMENT"
    if status in {"READY_FOR_CENTRAL_APPROVAL", "WORK_COMPLETED", "DISPUTED", "REOPENED"}:
        return "ADDRESSAL"
    if lane == "HUMAN_QUEUE":
        return "ADDRESSAL"
    if lane == "AI_LANE":
        return "AGENT_1"
    return None


def case_summary(row, rows):
    shield = row["shield"]
    members = sum(r["incident_id"] == row["incident_id"] for r in rows) if row["show_incident"] else None
    use_incident_state = row["show_incident"] or (shield and row["whole_incident"] and row["isolated"])
    status = workflow_status(row, incident_visible=use_incident_state)
    lane = row["routing_lane"] if use_incident_state else row["grievance_lane"]
    if shield and not lane:
        lane = "HUMAN_QUEUE"
    return {
        "id": row["public_id"],
        "incident_id": row["incident_code"] if row["show_incident"] else None,
        "status": status,
        "next_actor": next_actor(status, lane, judge_pending=row["judge_pending"] and use_incident_state),
        "shielded": shield,
        "taluka": None if shield else row["taluka_name"],
        "landmark": None if shield else reviewed_landmark(row["public_id"]),
        "cluster_count": members,
        "sla_deadline": row["sla_deadline"] if row["show_incident"] else None,
        "submitted_at": None if shield else row["submitted_at"],
        "trace_url": None if shield else approved_trace(row["public_id"]),
    }


def recent(db, allowed, limit, offset=0):
    rows = public_cases(db, allowed)
    now = datetime.now(timezone.utc)
    active = [r for r in rows if r["grievance_status"] not in {"CLOSED", "RESOLVED"}]
    disclosed = [r for r in active if r["show_incident"]]
    deadlines = [r["sla_deadline"] for r in disclosed if r["sla_deadline"]]
    return {
        "cases": [case_summary(r, rows) for r in rows[offset:offset+limit]],
        "total": len(rows),
        "metrics": {
            "window_minutes": ROLLING_MINUTES,
            "throughput": sum(bool(r["submitted_at"] and r["submitted_at"] >= now - timedelta(minutes=ROLLING_MINUTES)) for r in rows if not r["shield"]),
            "active_grievances": sum(not r["shield"] for r in active),
            "active_incidents": len({r["incident_id"] for r in disclosed}),
            "sla_risk": ("BREACHED" if any(d <= now for d in deadlines) else
                         "AT_RISK" if any(d <= now + timedelta(hours=6) for d in deadlines) else
                         "ON_TRACK" if deadlines else "UNAVAILABLE"),
        },
    }


def safe_audit(row, shield, precedents):
    action = row["action"]
    stage, summary = ACTIONS[action]
    actor = row["actor"] if row["actor"] in {"AI_SYSTEM", "HUMAN_OFFICER", "CITIZEN"} else "SYSTEM"
    if action.startswith("grievance.feedback."):
        actor = "CITIZEN"
    elif action.startswith("officer."):
        actor = "HUMAN_OFFICER"
    transition = {"planner.degraded": "DEGRADED", "grievance.feedback.dispute": "DISPUTE_REOPEN", "judge.degraded": "DEGRADED"}.get(action)
    result = dict(stage=stage, kind=action, actor=actor, summary=summary, transition=transition)
    if action == "officer.incident_resolution_reopened":
        result["transition"] = "DISPUTE_REOPEN"
    elif action == "judge.addressal_review":
        result["transition"] = "READY_FOR_CENTRAL_APPROVAL"
    if shield:
        if action == "comp3.routed":
            result.update(verdict="HUMAN_QUEUE", policy_rule="PROTECTED_REVIEW")
        if action == "judge.apply":
            verdict = (row["metadata"] or {}).get("decision")
            if verdict in ("PASS", "REVISION_REQUESTED", "DEGRADED_JUDGE"):
                result["verdict"] = verdict
        return result
    metadata, model_meta = row["metadata"] or {}, row["model_meta"] or {}
    audit = metadata.get("ai_audit") or {}
    explanation_stage = EXPLANATION_STAGES.get(stage)
    candidate = metadata.get("public_explanation") or model_meta.get("public_explanation")
    if explanation_stage:
        explanation = approved_explanation(explanation_stage, candidate)
        if explanation:
            result["summary"] = " ".join(explanation)
    verdict = metadata.get("decision") or metadata.get("lane") or model_meta.get("intake_decision")
    confidence = audit.get("confidence")
    if isinstance(confidence, (float, int)) and not isinstance(confidence, bool) and 0 <= confidence <= 1:
        result["confidence"] = confidence
    model = audit.get("model")
    if isinstance(model, str) and re.fullmatch(r"(?:rules-based-router|synthetic-directory-executor|(?:deepseek|gemini|gpt|text-embedding)[a-zA-Z0-9_./:-]{0,100})", model):
        result["model"] = model
    rule = row["reason_code"]
    if action == "outbox.dispatched" and rule in {"SANDBOXED", "DELIVERED"}:
        result["channel"] = "OUTBOX"
        result["dispatch_status"] = rule
        result["summary"] = ("The sandbox recorded the dispatch without contacting a real recipient."
                             if rule == "SANDBOXED" else "The transport recorded delivery.")
    if isinstance(rule, str) and rule in POLICY_RULES:
        result["policy_rule"] = rule
    if isinstance(verdict, str) and verdict in VERDICTS:
        result["verdict"] = verdict
    if stage == "ENRICHMENT":
        health = metadata.get("context_health")
        if health in ("NOVEL_CASE", "DEGRADED_VECTOR"):
            result["retrieval"] = health
        if health == "DEGRADED_VECTOR":
            result["transition"] = "DEGRADED"
        elif precedents:
            result["precedent_ids"] = precedents
    return result


def collect(db, members, root, incident):
    grievance_ids = [r["grievance_id"] for r in members]
    drafts = [r["draft_id"] for r in members if r["draft_id"]]
    audits = db.execute("""
        SELECT id,action,created_at,reason_code,metadata,model_meta,grievance_id,
               COALESCE(actor_type,actor) AS actor
        FROM audit_logs
        WHERE (grievance_id=ANY(%s) OR draft_id=ANY(%s::uuid[])
               OR (incident_id=%s AND grievance_id IS NULL AND draft_id IS NULL))
          AND action=ANY(%s)
        ORDER BY created_at,id
    """, (grievance_ids,drafts,incident,list(ACTIONS))).fetchall()
    candidates = {p for r in members for p in r["precedent_ids"] if CODE.fullmatch(p)}
    historical = {r["grievance_id"] for r in db.execute("""
        SELECT grievance_id FROM grievances
        WHERE grievance_id=ANY(%s) AND is_historical AND NOT sensitive AND NOT identity_hiding
    """, (list(candidates),)).fetchall()} if candidates and not root["shield"] else set()
    precedent_by_case = {r["grievance_id"]: [p for p in r["precedent_ids"] if p in historical][:5]
                         for r in members}
    events = [(f"audit:{a['id']}", a["created_at"],
               safe_audit(a, root["shield"], precedent_by_case.get(a["grievance_id"], []))) for a in audits]
    status = workflow_status(root, incident_visible=bool(incident))
    lane = root["routing_lane"] if incident else root["grievance_lane"]
    if root["shield"] and not lane:
        lane = "HUMAN_QUEUE"
    state_at = max(stamp for stamp in (root["updated_at"], root["incident_updated_at"] if incident else None)
                   if stamp is not None)
    if status in STATUS_STAGES:
        stage = STATUS_STAGES[status]
        transition = ("DISPUTE_REOPEN" if status in {"DISPUTED","REOPENED"} else status)
        events.append((f"portal:{status}:{state_at.isoformat()}", state_at,
                       dict(stage=stage,kind="portal.status",actor="SYSTEM",summary=(
                           f"Citizen portal status: {status.replace('_', ' ').lower()}."),
                           transition=transition,channel="PORTAL",dispatch_status="RECORDED")))
    # Older incidents did not emit a routed audit when their policy gate sent
    # an attached report to Addressal. Give those replays a recorded handoff.
    if lane == "HUMAN_QUEUE" and status in {"OPEN", "IN_REVIEW"} and not any(
        a["action"] == "comp3.routed" and (a["metadata"] or {}).get("lane") == lane for a in audits
    ):
        events.append((f"addressal:{state_at.isoformat()}", state_at, dict(
            stage="POLICY", kind="comp3.routed", actor="SYSTEM", verdict=lane,
            summary="The incident is with Addressal for review and department assignment.",
        )))
    aggregate_ids = grievance_ids + ([str(incident)] if incident else [])
    policy_events = {"ROUTE_READY", "INCIDENT_PLANNER_REQUESTED"}
    types = policy_events if root["shield"] else policy_events | CHANNELS.keys()
    outbox = db.execute("""
        SELECT event_id,event_type,status,created_at,sent_at,next_attempt_at,
               payload->'routing'->>'lane' AS route_lane,
               payload->'routing'->>'reason_code' AS route_rule
        FROM outbox_events WHERE aggregate_id=ANY(%s) AND event_type=ANY(%s)
    """, (aggregate_ids,sorted(types))).fetchall()
    for row in outbox:
        kind = row["event_type"]
        if kind in policy_events:
            if not incident and kind == "INCIDENT_PLANNER_REQUESTED":
                continue
            payload = dict(stage="POLICY", kind=kind, actor="SYSTEM",
                           summary=("Enrichment recorded a proposed handling lane for the policy handoff."
                                    if kind == "ROUTE_READY" else
                                    "The workflow admitted the incident to AI planning and queued the Planner."))
            if root["shield"]:
                if kind == "ROUTE_READY":
                    payload.update(verdict="HUMAN_QUEUE", policy_rule="PROTECTED_REVIEW")
            elif kind == "INCIDENT_PLANNER_REQUESTED":
                payload.update(policy_rule="PLANNER_ADMITTED", verdict="AI_LANE")
            else:
                if row["route_rule"] in POLICY_RULES:
                    payload["policy_rule"] = row["route_rule"]
                # Keep the proposal in the feed. The graph uses the routed audit and live owner.
                if row["route_lane"] in {"AI_LANE","HUMAN_QUEUE"}:
                    payload["verdict"] = row["route_lane"]
            events.append((f"policy:{row['event_id']}",row["created_at"],payload))
            continue
        channel = CHANNELS[kind]
        for status, stamp in [("PENDING",row["created_at"]), (row["status"],row["sent_at"] or row["next_attempt_at"])]:
            if status == "PENDING" and stamp != row["created_at"]:
                continue
            events.append((f"outbox:{row['event_id']}:{status}", stamp,
                           dict(stage="OPERATIONS",kind=row["event_type"],actor="SYSTEM",
                                summary=("The outbox processed this dispatch." if channel == "OUTBOX" and status == "SENT"
                                         else f"{channel.title()} dispatch {status.lower()}."),
                                channel=channel,dispatch_status=status)))
    if incident:
        orders = db.execute("""
            SELECT id,created_at FROM incident_work_orders
            WHERE incident_id=%s AND (%s OR NOT is_redacted)
            ORDER BY created_at,id
        """, (incident,root["shield"])).fetchall()
        for order in orders:
            events.append((f"work-order:{order['id']}:assigned",order["created_at"],
                           dict(stage="OPERATIONS",kind="work_order.assigned",actor="SYSTEM",
                                summary="A work order was assigned to the department.",transition="WAITING_ON_DEPT")))
        alerts = db.execute("""
            SELECT a.work_order_id,a.deadline_version,a.tier,a.audience_key,a.created_at
            FROM sla_alert_log a JOIN incident_work_orders w ON w.id=a.work_order_id
            WHERE w.incident_id=%s
        """, (incident,)).fetchall()
        for alert in alerts:
            tier = alert["tier"]
            if tier in {"WATCH", "AT_RISK", "CRITICAL", "BREACHED"}:
                source = f"sla:{alert['work_order_id']}:{alert['deadline_version']}:{tier}:{alert['audience_key']}"
                events.append((source,alert["created_at"],
                               dict(stage="OPERATIONS",kind="sla.warning",actor="SYSTEM",
                                    summary=f"SLA watchdog recorded {tier.replace('_', ' ').lower()}.",
                                    verdict=tier)))
    return events


def read_case(db, allowed, case_id, *, after=0, limit=250, history=False):
    rows = public_cases(db, allowed, case_id)
    matching = [r for r in rows if r["public_id"] == case_id or
                (r["show_incident"] and r["incident_code"] == case_id)]
    if not matching:
        return None
    root = matching[0]
    incident_view = case_id.startswith("INC-")
    incident = root["incident_id"] if root["show_incident"] or (
        root["shield"] and root["whole_incident"] and root["isolated"]
    ) else None
    # Scope and privacy changes start a different ledger. A stale cursor cannot
    # skip initial events from the new scope.
    members = matching if incident_view else [root]
    scope = f"workflow-v3:{case_id}:{incident or 'case'}:" + ",".join(sorted(r["public_id"] for r in members))
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (scope,))
    source = collect(db, members, root, incident)
    if not incident_view:
        source = [(key, stamp, event) for key, stamp, event in source
                  if stamp >= root["submitted_at"] or event["stage"] == "INTAKE"]
    ordered = sorted({key:(stamp,event) for key,stamp,event in source}.items(), key=lambda item:item[1][0])
    known = {row["source_key"] for row in db.execute(
        "SELECT source_key FROM telemetry_events WHERE scope_id=%s", (scope,)).fetchall()}
    new_events = [(key,stamp,event) for key,(stamp,event) in ordered if key not in known]
    if new_events:
        with db.cursor() as cursor:
            cursor.executemany("""
                INSERT INTO telemetry_events(scope_id,source_key,occurred_at,event)
                VALUES (%s,%s,%s,%s) ON CONFLICT (scope_id,source_key) DO NOTHING
            """, [(scope,key,stamp,Jsonb(event)) for key,stamp,event in new_events])
    tip = db.execute("SELECT COALESCE(max(event_id),0) AS id FROM telemetry_events WHERE scope_id=%s",
                     (scope,)).fetchone()["id"]
    cursor_valid = not after or bool(db.execute(
        "SELECT 1 FROM telemetry_events WHERE scope_id=%s AND event_id=%s", (scope,after)).fetchone())
    events = db.execute("""
        SELECT event_id,occurred_at,event FROM telemetry_events
        WHERE scope_id=%s AND event_id>%s
        ORDER BY event_id LIMIT %s
    """, (scope,after if cursor_valid else 0,limit+1)).fetchall()
    context = case_summary(root,rows)
    context["id"] = case_id
    if incident:
        statuses = db.execute("""
            SELECT w.status, count(*) AS count
            FROM incident_work_orders w JOIN incidents i USING(incident_id)
            WHERE w.incident_id=%s AND w.work_round=i.work_round AND w.superseded_by IS NULL
            GROUP BY w.status ORDER BY w.status
        """, (incident,)).fetchall()
        allowed = {"ASSIGNED", "IN_PROGRESS", "PARTIALLY_RESOLVED", "PENDING_VERIFICATION",
                   "REVISION_REQUESTED", "VERIFIED_PASS", "WORK_COMPLETED", "WAIVED", "RETURNED"}
        context["department_work"] = [row for row in statuses if row["status"] in allowed]
    if incident_view:
        context["status"] = root["incident_status"]
        context["next_actor"] = next_actor(root["incident_status"], root["routing_lane"], judge_pending=root["judge_pending"])
        context["trace_url"] = None
    batch = [TelemetryEvent(event_id=str(row["event_id"]),case_id=case_id,
                            occurred_at=row["occurred_at"],**row["event"]).model_dump(mode="json")
             for row in events[:limit]]
    return dict(case=context,events=batch,high_water=str(tip),
                next_cursor=batch[-1]["event_id"] if len(events)>limit else None,
                reset=not cursor_valid and not history)
