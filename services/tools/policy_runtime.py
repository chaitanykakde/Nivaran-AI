"""Atomic local/live integration of validated snapshots and existing cases.

Activation deliberately applies the whole open set in one transaction. This is
suitable for the hackathon/local rollout; no asynchronous stale-privacy window.
"""
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from nivaran_catalog import live_policy
from nivaran_catalog.policy_snapshots import DIRECTORY, MASTER
from nivaran_contracts.tokens import generate_blind_relay_alias

TERMINAL = {"RESOLVED", "CLOSED"}


def project_catalog(db, engine):
    files = engine.document["files"]
    directory_columns = list(files[DIRECTORY][0])
    # Column names come only from the strict snapshot schema, never a request.
    for table, rows, columns, key in (
        ("department_directory", files[DIRECTORY], directory_columns, "department_id"),
        ("category_master", files[MASTER], list(files[MASTER][0]), "category_id"),
    ):
        columns = list(columns)
        if table == "category_master":
            columns.append("policy_version")
        placeholders = ",".join("%s" for _ in columns)
        assignments = ",".join(f"{column}=EXCLUDED.{column}" for column in columns if column != key)
        query = f"INSERT INTO {table} ({','.join(columns)}) VALUES ({placeholders}) ON CONFLICT ({key}) DO UPDATE SET {assignments},updated_at=now()"
        for row in rows:
            values = {**row, "policy_version": engine.version}
            db.execute(query, tuple(values[column] for column in columns))


def apply_case(db, row, engine, *, record_history=True):
    decision = live_policy.assess(engine, row)
    meta = live_policy.metadata(row)
    previous = meta.get("policy_decision")
    meta.update(policy_version=engine.version, policy_decision=decision.model_dump(mode="json"))
    # Preserve the original report and prior decisions; the history stores no answer values.
    if record_history:
        db.execute("""INSERT INTO policy_case_decisions(grievance_id,version,previous_department,previous_deadline,decision)
                      VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                   (row["grievance_id"],engine.version,row["responsible_department_id"],row.get("sla_due_at"),Jsonb(meta["policy_decision"])))
    alias = row.get("anon_relay_token")
    if decision.mask_identity:
        alias = alias or generate_blind_relay_alias()
    due = decision.sla_due_at
    if due is None:
        raise ValueError("Stored grievances require an original timestamp")
    human = decision.requires_review or not decision.answers_complete
    reason = decision.reason_code if decision.requires_review else "POLICY_INFORMATION_REQUIRED" if not decision.answers_complete else row.get("routing_reason_code")
    db.execute("""UPDATE grievances SET responsible_department_id=%s,sla_due_at=%s,
                   sensitive=%s,identity_hiding=%s,privacy_mode=%s,anon_relay_token=%s,
                   human_review=human_review OR %s,
                   routing_lane=CASE WHEN %s THEN 'HUMAN_QUEUE' ELSE routing_lane END,
                   routing_reason_code=CASE WHEN %s THEN %s ELSE routing_reason_code END,
                   ext_metadata=%s,updated_at=now() WHERE grievance_id=%s""",
               (decision.department_id,due,decision.sensitive,decision.identity_hiding,decision.privacy_mode,alias,
                decision.requires_review,human,human,reason,Jsonb(meta),row["grievance_id"]))
    from services.tools.escalation import sync_id
    sync_id(db,row["grievance_id"])
    if previous != meta["policy_decision"]:
        db.execute("""INSERT INTO audit_logs(actor,actor_type,actor_id,action,grievance_id,incident_id,reason_code,metadata)
                      VALUES ('SYSTEM_WORKER','SYSTEM_WORKER','policy-runtime','policy.applied',%s,%s,%s,%s)""",
                   (row["grievance_id"],row.get("incident_id"),reason,Jsonb({"version":engine.version,
                    "old_deadline":row["sla_due_at"].isoformat() if row.get("sla_due_at") else None,
                    "new_deadline":due.isoformat(),"missing_fields":list(decision.missing_fields),"invalid_fields":list(decision.invalid_fields)})))
    return decision


def apply_active(db):
    if not live_policy.enabled():
        return None
    with db.cursor(row_factory=dict_row) as cursor:
        state = cursor.execute("SELECT * FROM policy_active WHERE singleton FOR UPDATE").fetchone()
        if not state or not state["version"]:
            return None
        engine = live_policy.current(cursor, require_ready=False)
        job = cursor.execute("SELECT * FROM policy_application_jobs WHERE activation_id=%s FOR UPDATE",(state["activation_id"],)).fetchone()
        if state["runtime_enabled"] and job["status"] == "COMPLETE":
            return {"version":engine.version,"processed":job["processed_count"],"already_applied":True}
        project_catalog(cursor, engine)
        # Lock parents before members, matching the existing officer workflow.
        parents = cursor.execute("""SELECT i.* FROM incidents i WHERE EXISTS (
                   SELECT 1 FROM grievances g WHERE g.incident_id=i.incident_id AND NOT g.is_historical
                   AND g.status NOT IN ('RESOLVED','CLOSED')) ORDER BY i.incident_id FOR UPDATE OF i""").fetchall()
        rows = cursor.execute("""SELECT * FROM grievances WHERE NOT is_historical
                    AND status NOT IN ('RESOLVED','CLOSED') ORDER BY grievance_id FOR UPDATE""").fetchall()
        decisions = {row["grievance_id"]:apply_case(cursor,row,engine) for row in rows}
        for parent in parents:
            members = [row for row in rows if row.get("incident_id") == parent["incident_id"]]
            outcomes = [decisions[row["grievance_id"]] for row in members]
            departments = {outcome.department_id for outcome in outcomes}
            department = next(iter(departments)) if len(departments) == 1 else "D020"
            protected = any(outcome.mask_identity for outcome in outcomes)
            old_orders = cursor.execute("""SELECT * FROM incident_work_orders WHERE incident_id=%s AND work_round=%s
                          AND status NOT IN ('WORK_COMPLETED','VERIFIED_PASS','WAIVED','RETURNED') FOR UPDATE""",
                          (parent["incident_id"],parent["work_round"])).fetchall()
            # Existing field work is retained, but must be explicitly reviewed
            # under changed evidence/routing rules rather than auto-resubmitted.
            handoff = bool(old_orders)
            if handoff:
                cursor.execute("""UPDATE incident_work_orders SET status='RETURNED',updated_at=now()
                                  WHERE incident_id=%s AND work_round=%s AND status NOT IN ('WORK_COMPLETED','VERIFIED_PASS','WAIVED','RETURNED')""",
                               (parent["incident_id"],parent["work_round"]))
                cursor.execute("UPDATE joint_work_orders SET status='SUPERSEDED',updated_at=now() WHERE incident_id=%s",(parent["incident_id"],))
            human = handoff or protected or len(departments)>1 or any(outcome.requires_review or not outcome.answers_complete for outcome in outcomes)
            cursor.execute("""UPDATE incidents SET department_id=%s,sla_deadline=%s,workflow_version=workflow_version+1,
                           is_private_isolated=is_private_isolated OR %s,work_round=work_round+%s,
                           routing_lane=CASE WHEN %s THEN 'HUMAN_QUEUE' ELSE routing_lane END,
                           status=CASE WHEN %s THEN 'IN_REVIEW' ELSE status END,updated_at=now()
                           WHERE incident_id=%s""",
                           (department,min(outcome.sla_due_at for outcome in outcomes),protected,int(handoff),human,handoff,parent["incident_id"]))
            if human:
                cursor.execute("""UPDATE grievances SET routing_lane='HUMAN_QUEUE',human_review=true,
                               routing_reason_code=CASE WHEN %s THEN 'POLICY_HANDOFF_REQUIRED' ELSE routing_reason_code END
                               WHERE incident_id=%s AND NOT is_historical AND status NOT IN ('RESOLVED','CLOSED')""",
                               (handoff,parent["incident_id"]))
        # Completed live cases keep dates/status/history, while newly protected
        # details stop being visible through old projections immediately.
        cursor.execute("""UPDATE grievances g SET sensitive=g.sensitive OR c.sensitive,
                          identity_hiding=g.identity_hiding OR c.identity_hiding,
                          privacy_mode=CASE WHEN c.sensitive OR c.identity_hiding THEN 'MASKED_RELAY' ELSE g.privacy_mode END,
                          anon_relay_token=CASE WHEN (c.sensitive OR c.identity_hiding) AND g.anon_relay_token IS NULL
                              THEN 'ANON-'||replace(gen_random_uuid()::text,'-','') ELSE g.anon_relay_token END
                          FROM category_master c WHERE g.category_id=c.category_id AND NOT g.is_historical
                          AND g.status IN ('RESOLVED','CLOSED')""")
        cursor.execute("""UPDATE incidents i SET is_private_isolated=true WHERE EXISTS (
                          SELECT 1 FROM grievances g WHERE g.incident_id=i.incident_id AND NOT g.is_historical
                          AND (g.sensitive OR g.identity_hiding))""")
        cursor.execute("UPDATE policy_active SET runtime_enabled=true WHERE singleton")
        for row in rows:
            cursor.execute("""INSERT INTO outbox_events(idempotency_key,event_type,aggregate_type,aggregate_id,payload)
                              VALUES (%s,'ROUTE_READY','GRIEVANCE',%s,%s) ON CONFLICT DO NOTHING""",
                           (f"policy-route:{row['grievance_id']}:{engine.version}",row["grievance_id"],
                            Jsonb({"grievance_id":row["grievance_id"],"policy_version":engine.version})))
        cursor.execute("""UPDATE policy_application_jobs SET status='COMPLETE',processed_count=%s,completed_at=now(),
                          updated_at=now(),outcome='APPLIED' WHERE activation_id=%s""",(len(rows),state["activation_id"]))
        cursor.execute("""UPDATE policy_application_jobs SET status='COMPLETE',completed_at=now(),outcome='SUPERSEDED',updated_at=now()
                          WHERE status='PENDING' AND activation_id<>%s""",(state["activation_id"],))
        return {"version":engine.version,"processed":len(rows),"already_applied":False}


def assert_incident_current(db, incident_id):
    engine = live_policy.current(db)
    if engine is None:
        return True
    row = db.execute("""SELECT 1 FROM grievances WHERE incident_id=%s AND NOT is_historical AND
                 (ext_metadata->>'policy_version' IS DISTINCT FROM %s OR
                  ext_metadata->'policy_decision'->>'category_id' IS DISTINCT FROM category_id OR
                  COALESCE((ext_metadata->'policy_decision'->>'requires_review')::boolean,true) OR
                  NOT COALESCE((ext_metadata->'policy_decision'->>'answers_complete')::boolean,false)) LIMIT 1""",
                 (incident_id,engine.version)).fetchone()
    return row is None


def overlay_routing(db, row, previous):
    engine = live_policy.current(db,lock=True)
    if engine is None:
        return previous
    from dataclasses import replace
    decision = apply_case(db,row,engine)
    locked = decision.requires_review or not decision.answers_complete
    return replace(previous,department_id=decision.department_id,sla_days=decision.sla_days,
                   sensitive=decision.sensitive,identity_hiding=decision.identity_hiding,
                   auto_resolution_allowed=decision.auto_resolution_allowed,locked=locked,
                   lane='HUMAN_QUEUE' if locked else 'AI_LANE',
                   reason_code=decision.reason_code if decision.requires_review else 'POLICY_INFORMATION_REQUIRED' if locked else previous.reason_code,
                   reasons=tuple(decision.review_reasons))


def update_answers(db, grievance_id, answers):
    from domain.policy_intake import clean_answers
    engine = live_policy.current(db,lock=True)
    if engine is None:
        raise ValueError("No managed policy is active")
    identity = db.execute("SELECT incident_id FROM grievances WHERE grievance_id=%s",(grievance_id,)).fetchone()
    if not identity:
        raise ValueError("Report is unavailable")
    incident_id = identity["incident_id"]
    parent = None
    if incident_id:
        parent = db.execute("SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE",(incident_id,)).fetchone()
    row = db.execute("SELECT * FROM grievances WHERE grievance_id=%s FOR UPDATE",(grievance_id,)).fetchone()
    if row["is_historical"] or row["status"] in TERMINAL:
        raise ValueError("Completed history cannot be edited through policy follow-up")
    meta = live_policy.metadata(row)
    meta["policy_answers"] = {**meta.get("policy_answers",{}),**clean_answers(engine,answers)}
    row["ext_metadata"] = meta
    outcome = apply_case(db,row,engine)
    if parent:
        db.execute("""UPDATE incidents SET workflow_version=workflow_version+1,
                      routing_lane=CASE WHEN %s THEN 'HUMAN_QUEUE' ELSE routing_lane END,updated_at=now()
                      WHERE incident_id=%s""",(outcome.requires_review or not outcome.answers_complete,incident_id))
    if row.get("routing_reason_code") == "POLICY_INFORMATION_REQUIRED" and outcome.answers_complete and not outcome.requires_review:
        db.execute("""UPDATE grievances SET human_review=false,routing_lane=NULL,routing_reason_code=NULL
                      WHERE grievance_id=%s""",(grievance_id,))
        if parent and not parent["ai_taken_over_at"] and assert_incident_current(db,incident_id):
            db.execute("UPDATE incidents SET routing_lane=NULL,updated_at=now() WHERE incident_id=%s",(incident_id,))
    db.execute("""INSERT INTO audit_logs(actor,actor_type,actor_id,action,grievance_id,metadata)
                  VALUES ('CITIZEN','SYSTEM_WORKER','policy-followup','policy.answers_updated',%s,%s)""",
               (grievance_id,Jsonb({"version":engine.version,"fields":sorted(answers)})))
    if outcome.answers_complete:
        from hashlib import sha256
        # Deduplicate retries without putting citizen answer values in events.
        import json
        fingerprint = sha256(json.dumps(meta.get("policy_answers",{}),sort_keys=True,default=str).encode()).hexdigest()
        db.execute("""INSERT INTO outbox_events(idempotency_key,event_type,aggregate_type,aggregate_id,payload)
                      VALUES (%s,'ROUTE_READY','GRIEVANCE',%s,%s) ON CONFLICT DO NOTHING""",
                   (f"policy-answers:{grievance_id}:{engine.version}:{fingerprint}",grievance_id,
                    Jsonb({"grievance_id":grievance_id,"policy_version":engine.version})))
    return outcome


def refresh_incident(db, incident_id):
    """Refresh corrected/reopened reports while keeping explicit human ownership."""
    engine = live_policy.current(db)
    if engine is None:
        return
    rows = db.execute("""SELECT * FROM grievances WHERE incident_id=%s AND NOT is_historical
                         AND status NOT IN ('RESOLVED','CLOSED') ORDER BY grievance_id FOR UPDATE""",(incident_id,)).fetchall()
    if not rows:
        return
    outcomes = [apply_case(db,row,engine,record_history=False) for row in rows]
    departments = {outcome.department_id for outcome in outcomes}
    db.execute("""UPDATE incidents SET department_id=%s,sla_deadline=%s,workflow_version=workflow_version+1,
                  is_private_isolated=is_private_isolated OR %s,updated_at=now() WHERE incident_id=%s""",
               (next(iter(departments)) if len(departments)==1 else 'D020',min(outcome.sla_due_at for outcome in outcomes),
                any(outcome.mask_identity for outcome in outcomes),incident_id))
