"""Transactional, per-grievance ownership ladder. No model or external contacts.

Callers lock active policy, parent incident, then grievance before mutating state.
All timestamps are timezone-aware and injected clocks are for offline tests only.
"""
import os
from datetime import datetime, timedelta, timezone

from psycopg.rows import dict_row

from nivaran_catalog import live_policy
from services.tools.outbox import publish

LEVELS = ('DUTY', 'SUPERVISOR', 'SENIOR')
DONE = {'RESOLVED', 'CLOSED'}
PAUSED = DONE | {'RESOLVED_PENDING_ACK'}


def enabled():
    return os.getenv('NIVARAN_ESCALATION', '0') == '1' and live_policy.enabled()


def clock(now=None):
    value = now or datetime.now(timezone.utc)
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('Escalation requires an aware timestamp')
    return value


def owners(db):
    """Idempotent demo directory; labels do not create users or modify permissions."""
    db.execute("""INSERT INTO escalation_owners(department_id,level,owner_key,display_name)
                  SELECT d.department_id,l.level,'demo:'||d.department_id||':'||lower(l.level),
                         'Demo '||lower(l.level)||' officer — '||d.department_name
                  FROM department_directory d CROSS JOIN (VALUES ('DUTY'),('SUPERVISOR'),('SENIOR')) l(level)
                  ON CONFLICT (department_id,level) DO NOTHING""")


def emit(db, row, state, key, kind, reason, now, *, from_level=None, notify=True):
    event = db.execute("""INSERT INTO escalation_events(grievance_id,trigger_key,kind,reason,from_level,to_level,
                      owner_key,department_id,level_started_at,level_due_at,service_due_at,policy_version,occurred_at)
                      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                      ON CONFLICT (grievance_id,trigger_key) DO NOTHING RETURNING event_id""",
                      (row['grievance_id'],key,kind,reason,from_level,state['level'],state['owner_key'],
                       state['department_id'],state['level_started_at'],state['level_due_at'],
                       state['service_due_at'],state['policy_version'],now)).fetchone()
    if not event:
        return False
    db.execute("""INSERT INTO audit_logs(actor,actor_type,actor_id,action,grievance_id,incident_id,reason_code,metadata)
                  VALUES ('SYSTEM_WORKER','SYSTEM_WORKER','escalation','escalation.changed',%s,%s,%s,
                  jsonb_build_object('event_id',%s::text,'kind',%s::text,'level',%s::text,'policy_version',%s::text))""",
               (row['grievance_id'],row.get('incident_id'),reason,str(event['event_id']),kind,state['level'],state['policy_version']))
    if notify:
        # Payload is deliberately an immutable event reference, never case text/PII.
        publish(db,'ESCALATION_NOTIFY',f"escalation:{event['event_id']}",row['grievance_id'],
                {'event_id':str(event['event_id'])})
    return True


def sync_case(db, row, *, now=None):
    """Apply current effective department/windows without resetting age or level."""
    if not enabled() or row['is_historical'] or row['status'] in DONE:
        return None
    meta = live_policy.metadata(row)
    decision = meta.get('policy_decision') or {}
    if not meta.get('policy_version') or not row.get('sla_due_at'):
        return None
    now = clock(now)
    owners(db)
    state = db.execute('SELECT * FROM case_escalations WHERE grievance_id=%s FOR UPDATE',(row['grievance_id'],)).fetchone()
    hours = decision.get('escalation_hours') or [24,12]
    department = row['responsible_department_id']
    level = state['level'] if state else 'DUTY'
    owner = db.execute('SELECT owner_key FROM escalation_owners WHERE department_id=%s AND level=%s',
                       (department,level)).fetchone()['owner_key']
    started = state['level_started_at'] if state else row['submitted_at']
    due = row['sla_due_at'] if level == 'DUTY' else started+timedelta(hours=hours[0 if level=='SUPERVISOR' else 1])
    new = dict(grievance_id=row['grievance_id'],department_id=department,level=level,owner_key=owner,
               level_started_at=started,level_due_at=due,service_due_at=row['sla_due_at'],
               supervisor_hours=hours[0],senior_hours=hours[1],policy_version=meta['policy_version'])
    if state and all(state[key] == value for key,value in new.items()):
        return state
    db.execute("""INSERT INTO case_escalations(grievance_id,department_id,level,owner_key,level_started_at,level_due_at,
                  service_due_at,supervisor_hours,senior_hours,policy_version)
                  VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                  ON CONFLICT (grievance_id) DO UPDATE SET department_id=EXCLUDED.department_id,owner_key=EXCLUDED.owner_key,
                  level_due_at=EXCLUDED.level_due_at,service_due_at=EXCLUDED.service_due_at,
                  supervisor_hours=EXCLUDED.supervisor_hours,senior_hours=EXCLUDED.senior_hours,
                  policy_version=EXCLUDED.policy_version,revision=case_escalations.revision+1,updated_at=now()""",
               tuple(new[key] for key in ('grievance_id','department_id','level','owner_key','level_started_at','level_due_at',
                                          'service_due_at','supervisor_hours','senior_hours','policy_version')))
    new = db.execute('SELECT * FROM case_escalations WHERE grievance_id=%s',(row['grievance_id'],)).fetchone()
    emit(db,row,new,f"policy:{new['revision']}",'POLICY_UPDATED' if state else 'DUTY_ASSIGNED',
         'ACTIVE_POLICY' if state else 'SUBMITTED',now,from_level=level if state else None)
    return new


def advance(db, row, key, reason, *, now=None):
    """Advance at most one level for one persisted trigger; callers own locks."""
    state = sync_case(db,row,now=now)
    if not state or row['status'] in DONE:
        return False
    now = clock(now)
    if db.execute('SELECT 1 FROM escalation_events WHERE grievance_id=%s AND trigger_key=%s',
                  (row['grievance_id'],key)).fetchone():
        return False
    level = state['level']
    if state['intervention_required']:
        return emit(db,row,state,key,'RECONCILED','TOP_LEVEL_ALREADY_FLAGGED',now,from_level=level,notify=False)
    target = LEVELS[min(2,LEVELS.index(level)+1)]
    intervention = level == 'SENIOR'
    due = state['level_due_at'] if intervention else now+timedelta(hours=state['supervisor_hours' if target=='SUPERVISOR' else 'senior_hours'])
    owner = db.execute('SELECT owner_key FROM escalation_owners WHERE department_id=%s AND level=%s',
                       (state['department_id'],target)).fetchone()['owner_key']
    updated = db.execute("""UPDATE case_escalations SET level=%s,owner_key=%s,
                  level_started_at=CASE WHEN %s THEN level_started_at ELSE %s END,
                  level_due_at=%s,intervention_required=%s,revision=revision+1,updated_at=now()
                  WHERE grievance_id=%s RETURNING *""",
                  (target,owner,intervention,now,due,intervention,row['grievance_id'])).fetchone()
    emit(db,row,updated,key,'INTERVENTION_REQUIRED' if intervention else 'ADVANCED',reason,now,from_level=level)
    db.execute("""UPDATE grievances SET routing_lane='HUMAN_QUEUE',human_review=true,solver_path='HUMAN',
                  routing_reason_code=%s,sla_breached=sla_breached OR sla_due_at<=%s,updated_at=now()
                  WHERE grievance_id=%s""",('ESCALATION_INTERVENTION' if intervention else 'ESCALATED',now,row['grievance_id']))
    if row.get('incident_id'):
        # Inference started at an older workflow version cannot close this case.
        db.execute("""UPDATE incidents SET routing_lane='HUMAN_QUEUE',workflow_version=workflow_version+1,
                      updated_at=now() WHERE incident_id=%s""",(row['incident_id'],))
    return True


def dispute(db, grievance_id, *, now=None, trigger=None):
    if not enabled():
        return False
    row = db.execute('SELECT * FROM grievances WHERE grievance_id=%s FOR UPDATE',(grievance_id,)).fetchone()
    if not row:
        return False
    now = clock(now)
    result = advance(db,row,trigger or f"dispute:{row['dispute_count']}",'CITIZEN_DISPUTE',now=now)
    state = db.execute('SELECT * FROM case_escalations WHERE grievance_id=%s',(grievance_id,)).fetchone()
    # A dispute that arrives after the service SLA consumes that same overdue
    # condition. A later watchdog scan waits for the supervisor's own timer.
    if state and row['sla_due_at'] <= now:
        emit(db,row,state,'service:'+row['sla_due_at'].astimezone(timezone.utc).isoformat(),'RECONCILED',
             'SERVICE_BREACH_COVERED_BY_DISPUTE',now,from_level=state['level'],notify=False)
    return result


def scan(db, *, now=None, limit=100, grievance_id=None):
    if not enabled():
        return 0
    now = clock(now)
    with getattr(db,"connection",db).cursor(row_factory=dict_row) as cursor:
        if live_policy.current(cursor,lock=True) is None:
            return 0
        # Candidate reads do not take member locks ahead of parent locks.
        candidates = cursor.execute("""SELECT g.grievance_id,g.incident_id FROM grievances g
                      LEFT JOIN case_escalations e USING(grievance_id)
                      WHERE NOT g.is_historical AND g.status NOT IN ('RESOLVED','CLOSED')
                        AND (%s::text IS NULL OR g.grievance_id=%s)
                        AND (e.grievance_id IS NULL OR (g.status<>'RESOLVED_PENDING_ACK' AND NOT e.intervention_required AND e.level_due_at<=%s)
                             OR (g.status IN ('DISPUTED','REOPENED') AND g.dispute_count>0 AND NOT EXISTS (
                                SELECT 1 FROM escalation_events x WHERE x.grievance_id=g.grievance_id
                                  AND x.trigger_key='dispute:'||g.dispute_count)))
                      ORDER BY COALESCE(e.level_due_at,g.sla_due_at),g.grievance_id LIMIT %s""",(grievance_id,grievance_id,now,limit)).fetchall()
        count = 0
        for identity in candidates:
            if identity['incident_id'] and not cursor.execute('SELECT 1 FROM incidents WHERE incident_id=%s FOR UPDATE SKIP LOCKED',
                                                            (identity['incident_id'],)).fetchone():
                continue
            row = cursor.execute('SELECT * FROM grievances WHERE grievance_id=%s FOR UPDATE SKIP LOCKED',
                                 (identity['grievance_id'],)).fetchone()
            if not row or row['status'] in DONE or row['incident_id'] != identity['incident_id']:
                continue
            state = sync_case(cursor,row,now=now)
            if not state or row['status'] in PAUSED:
                continue
            if row['status'] in {'DISPUTED','REOPENED'} and row['dispute_count']>0 and not cursor.execute(
                'SELECT 1 FROM escalation_events WHERE grievance_id=%s AND trigger_key=%s',
                (row['grievance_id'],f"dispute:{row['dispute_count']}")).fetchone():
                count += bool(dispute(cursor,row['grievance_id'],now=now))
                continue
            if state['level_due_at'] <= now and not state['intervention_required']:
                key = 'service:'+state['service_due_at'].astimezone(timezone.utc).isoformat() if state['level']=='DUTY' else f"timer:{state['revision']}:{state['level_due_at'].astimezone(timezone.utc).isoformat()}"
                count += bool(advance(cursor,row,key,'SERVICE_DEADLINE' if state['level']=='DUTY' else 'LEVEL_DEADLINE',now=now))
        return count


def snapshot(db, grievance_id):
    if not enabled():
        return None
    state = db.execute("""SELECT e.*,o.display_name FROM case_escalations e JOIN escalation_owners o USING(owner_key)
                          WHERE e.grievance_id=%s""",(grievance_id,)).fetchone()
    if not state:
        return None
    history = db.execute("""SELECT event_id,kind,reason,from_level,to_level,level_started_at,level_due_at,
                            service_due_at,policy_version,occurred_at FROM escalation_events
                            WHERE grievance_id=%s ORDER BY occurred_at,event_order""",(grievance_id,)).fetchall()
    result = {**state,'history':history}
    # Database-backed inbox delivery, separate from queuing the notification.
    result['notification_deliveries'] = db.execute("""SELECT o.status,o.retry_count,o.next_attempt_at,o.sent_at,x.event_id
                 FROM outbox_events o JOIN escalation_events x ON x.event_id::text=o.payload->>'event_id'
                 WHERE x.grievance_id=%s AND o.event_type='ESCALATION_NOTIFY'
                 ORDER BY x.occurred_at,x.event_order""",(grievance_id,)).fetchall()
    return result


def sync_id(db, grievance_id, *, now=None):
    if not enabled():
        return None
    with getattr(db,"connection",db).cursor(row_factory=dict_row) as cursor:
        row = cursor.execute('SELECT * FROM grievances WHERE grievance_id=%s',(grievance_id,)).fetchone()
        return sync_case(cursor,row,now=now) if row else None


def refresh_before_feedback(db, grievance_id):
    """A completed older-version case becomes current before it is reopened."""
    if not enabled():
        return
    engine = live_policy.current(db,lock=True)
    row = db.execute('SELECT * FROM grievances WHERE grievance_id=%s FOR UPDATE',(grievance_id,)).fetchone()
    if engine and row and not row['is_historical'] and live_policy.metadata(row).get('policy_version') != engine.version:
        from services.tools.policy_runtime import apply_case
        apply_case(db,row,engine)
