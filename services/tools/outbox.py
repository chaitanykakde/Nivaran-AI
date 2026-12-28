"""Transactional publishing and lease-based claims for incident agent workers."""
from uuid import uuid4

from psycopg.types.json import Jsonb


def publish(db, event_type, key, incident_id, payload):
    db.execute(
        """INSERT INTO outbox_events(idempotency_key,event_type,aggregate_type,aggregate_id,payload)
           VALUES (%s,%s,'INCIDENT',%s,%s) ON CONFLICT (idempotency_key) DO NOTHING""",
        (key, event_type, str(incident_id), Jsonb(payload)),
    )


def claim(db, event_type, *, aggregate_id=None):
    return db.execute(
        """WITH next_job AS (
             SELECT event_id FROM outbox_events WHERE event_type=%s AND status='PENDING'
               AND (%s::text IS NULL OR aggregate_id=%s)
               AND next_attempt_at<=now() AND (claim_until IS NULL OR claim_until<=now())
             ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED)
           UPDATE outbox_events o SET claim_until=now()+interval '60 seconds',claim_token=%s
           FROM next_job WHERE o.event_id=next_job.event_id RETURNING o.*""",
        (event_type, aggregate_id, aggregate_id, uuid4()),
    ).fetchone()


def fence(db, job):
    return db.execute(
        """SELECT 1 FROM outbox_events WHERE event_id=%s AND claim_token=%s
           AND status='PENDING' AND claim_until>now() FOR UPDATE""",
        (job["event_id"], job["claim_token"]),
    ).fetchone()


def finish(db, job, *, retry=False):
    db.execute(
        """UPDATE outbox_events SET claim_token=NULL,claim_until=NULL,
             retry_count=retry_count+CASE WHEN %s THEN 1 ELSE 0 END,
             status=CASE WHEN NOT %s THEN 'SENT' WHEN retry_count>=2 THEN 'FAILED' ELSE 'PENDING' END,
             next_attempt_at=now()+interval '10 seconds',
             sent_at=CASE WHEN NOT %s THEN now() ELSE sent_at END
           WHERE event_id=%s AND claim_token=%s""",
        (retry, retry, retry, job["event_id"], job["claim_token"]),
    )
