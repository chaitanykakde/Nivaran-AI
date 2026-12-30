"""Deliver escalation events to durable in-app inboxes in the same DB transaction.

Unique event/audience receipts make retries safe. No contact strings, complaint
text, citizen identity or authentication credentials enter notification payloads.
"""
import logging

from psycopg.rows import dict_row

from services.tools.escalation import enabled


def deliver(db, job):
    event = db.execute('SELECT * FROM escalation_events WHERE event_id=%s',
                       (job['payload']['event_id'],)).fetchone()
    if not event:
        raise ValueError('Escalation event is unavailable')
    for audience in ('OFFICER','CITIZEN'):
        db.execute("""INSERT INTO escalation_notifications(event_id,audience,grievance_id,department_id,
                      owner_key,level,kind,level_due_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                      ON CONFLICT (event_id,audience) DO NOTHING""",
                   (event['event_id'],audience,event['grievance_id'],event['department_id'],event['owner_key'],
                    event['to_level'],event['kind'],event['level_due_at']))
    db.execute("""UPDATE outbox_events SET status='SENT',sent_at=now(),claim_token=NULL,claim_until=NULL
                  WHERE event_id=%s""",(job['event_id'],))


def dispatch(db, *, limit=100):
    if not enabled():
        return 0
    with db.cursor(row_factory=dict_row) as cursor:
        jobs = cursor.execute("""SELECT * FROM outbox_events WHERE event_type='ESCALATION_NOTIFY'
                               AND status='PENDING' AND next_attempt_at<=now()
                               ORDER BY created_at,event_id LIMIT %s FOR UPDATE SKIP LOCKED""",(limit,)).fetchall()
        count = 0
        for job in jobs:
            try:
                # Failed delivery rolls back both inbox inserts, keeping a visible retry.
                with cursor.connection.transaction():
                    deliver(cursor,job)
                count += 1
            except Exception as exc:
                logging.getLogger(__name__).warning('Escalation inbox delivery failed for event %s (%s)',job['event_id'],type(exc).__name__)
                cursor.execute("""UPDATE outbox_events SET retry_count=retry_count+1,
                                  status=CASE WHEN retry_count>=4 THEN 'FAILED' ELSE 'PENDING' END,
                                  next_attempt_at=now()+interval '30 seconds' WHERE event_id=%s""",(job['event_id'],))
        return count
