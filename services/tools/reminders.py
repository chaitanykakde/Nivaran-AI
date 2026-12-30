"""Durable in-app reminders; silence never means consent or completion."""
import os
from psycopg.rows import dict_row


def enabled():
    return os.getenv('NIVARAN_DURABLE_INTAKE','0') == '1'


def scan(db, *, now=None, limit=100):
    if not enabled():
        return 0
    with getattr(db,'connection',db).cursor(row_factory=dict_row) as c:
        rows = c.execute("""SELECT draft_id,status,citizen_activity_at,
                    privacy_mode='MASKED_RELAY' OR urgency='CRITICAL' AS urgent
                    FROM intake_drafts d WHERE NOT EXISTS (SELECT 1 FROM draft_reminders r WHERE r.draft_id=d.draft_id AND r.stage=d.status AND r.activity_at=d.citizen_activity_at) AND status IN ('NEEDS_INFO','AWAITING_CONFIRM')
                    AND d.channel='WEB' AND nullif(d.ext_metadata->>'citizen_id','') IS NOT NULL
                    AND expires_at>COALESCE(%s,now())
                    AND citizen_activity_at<=COALESCE(%s,now())-interval '1 hour'
                    ORDER BY citizen_activity_at LIMIT %s FOR UPDATE SKIP LOCKED""",(now,now,limit)).fetchall()
        count=0
        for row in rows:
            new=c.execute("""INSERT INTO draft_reminders(draft_id,stage,activity_at,needs_officer_attention)
                         VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING reminder_id""",
                         (row['draft_id'],row['status'],row['citizen_activity_at'],row['urgent'])).fetchone()
            if new:
                c.execute("""INSERT INTO outbox_events(idempotency_key,event_type,aggregate_type,aggregate_id,payload)
                             VALUES (%s,'DRAFT_REMINDER_NOTIFY','DRAFT',%s,jsonb_build_object('reminder_id',%s::text))""",
                          ('draft-reminder:'+str(new['reminder_id']),str(row['draft_id']),str(new['reminder_id'])))
                count+=1
        return count


def dispatch(db, limit=100):
    if not enabled():
        return 0
    with getattr(db,'connection',db).cursor(row_factory=dict_row) as c:
        jobs=c.execute("""SELECT event_id,payload FROM outbox_events WHERE event_type='DRAFT_REMINDER_NOTIFY'
                         AND status='PENDING' AND next_attempt_at<=now() ORDER BY created_at
                         LIMIT %s FOR UPDATE SKIP LOCKED""",(limit,)).fetchall()
        for job in jobs:
            updated=c.execute("""UPDATE draft_reminders SET delivered_at=COALESCE(delivered_at,now())
                                  WHERE reminder_id=%s RETURNING reminder_id""",(job['payload']['reminder_id'],)).fetchone()
            c.execute("UPDATE outbox_events SET status=%s,sent_at=now() WHERE event_id=%s",
                      ('SENT' if updated else 'FAILED',job['event_id']))
        return len(jobs)
