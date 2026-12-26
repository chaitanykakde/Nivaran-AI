"""Brevo transactional delivery for account-owned, non-anonymous grievance updates.

Credentials and recipients are resolved server-side. No complaint text, receipt
capability, address, or photo is included in email. Provider errors are redacted.
"""
from __future__ import annotations
import os
from urllib.parse import urlencode, urlparse
import httpx


class EmailDeliveryError(RuntimeError):
    pass


def send_email(*, recipient: str, subject: str, text: str, event_id: str, client=None) -> str:
    key = os.getenv('BREVO_API_KEY', '')
    sender = os.getenv('BREVO_SENDER_EMAIL', '')
    if not key or not sender:
        raise EmailDeliveryError('Brevo is not configured')
    payload = {
        'sender': {'name': os.getenv('BREVO_SENDER_NAME', 'Nivaran AI'), 'email': sender},
        'to': [{'email': recipient}], 'subject': subject, 'textContent': text,
        'headers': {'IdempotencyKey': str(event_id)},
    }
    try:
        if client is None:
            with httpx.Client(timeout=15) as transport:
                response = transport.post('https://api.brevo.com/v3/smtp/email',
                                          headers={'api-key': key}, json=payload)
        else:
            response = client.post('https://api.brevo.com/v3/smtp/email',
                                   headers={'api-key': key}, json=payload)
    except httpx.RequestError:
        raise EmailDeliveryError('Brevo connection failed; retry required') from None
    if response.status_code != 201:
        raise EmailDeliveryError(f'Brevo rejected delivery (HTTP {response.status_code})')
    message_id = response.json().get('messageId')
    if not message_id:
        raise EmailDeliveryError('Brevo did not acknowledge delivery')
    return str(message_id)


def citizen_site() -> str:
    url = os.getenv('CITIZEN_PUBLIC_URL', '').rstrip('/')
    parsed = urlparse(url)
    if parsed.scheme != 'https' or not parsed.netloc or parsed.query or parsed.fragment:
        raise EmailDeliveryError('An HTTPS citizen site must be configured')
    return url


def status_message(grievance_id: str, status: str) -> tuple[str, str]:
    label = status.replace('_', ' ').title()
    link = citizen_site() + '/?' + urlencode({'grievance_id': grievance_id})
    return (f'{grievance_id}: {label}',
            f'Your grievance {grievance_id} is now {label}.\n\n'
            f'View progress and the next action: {link}\n\n'
            'Sign in to view your requests and respond to the department. '
            'No password or receipt token is needed by email.\n\nNivaran AI')


def dispatch_status_emails(conn, *, limit=20, sender=send_email) -> int:
    rows = conn.execute(
        """SELECT event_id, aggregate_id, payload, retry_count FROM outbox_events
           WHERE event_type='CITIZEN_EMAIL' AND status='PENDING'
             AND next_attempt_at <= NOW()
           ORDER BY created_at LIMIT %s FOR UPDATE SKIP LOCKED""", (limit,)).fetchall()
    delivered = 0
    for event_id, gid, payload, retries in rows:
        account = conn.execute(
            """SELECT c.email, c.is_verified FROM grievances g JOIN citizens c ON c.citizen_id=g.citizen_id
               WHERE g.grievance_id=%s AND g.privacy_mode='IDENTIFIED'
                 AND NOT g.identity_hiding AND NOT g.sensitive""", (gid,)).fetchone()
        if not account:
            conn.execute("UPDATE outbox_events SET status='FAILED' WHERE event_id=%s", (event_id,))
            continue
        if not account[1]:
            # Await email proof without sending case data to an unverified address.
            conn.execute("UPDATE outbox_events SET next_attempt_at=NOW()+INTERVAL '1 hour' WHERE event_id=%s", (event_id,))
            continue
        subject, text = status_message(str(gid), str(payload['status']))
        try:
            message_id = sender(recipient=account[0], subject=subject, text=text, event_id=str(event_id))
        except EmailDeliveryError:
            conn.execute(
                """UPDATE outbox_events SET retry_count=retry_count+1,
                   status=CASE WHEN retry_count>=9 THEN 'FAILED' ELSE 'PENDING' END,
                   next_attempt_at=NOW()+(LEAST(3600,30*power(2,LEAST(retry_count,7))) * INTERVAL '1 second')
                   WHERE event_id=%s""", (event_id,))
            continue
        conn.execute("UPDATE outbox_events SET status='SENT', sent_at=NOW() WHERE event_id=%s", (event_id,))
        conn.execute(
            """INSERT INTO audit_logs(actor,action,grievance_id,model_meta)
               VALUES('SYSTEM_WORKER','email.accepted',%s,%s::jsonb)""",
            (gid, __import__('json').dumps({'provider': 'brevo', 'message_id': message_id, 'event_id': str(event_id)})))
        delivered += 1
    return delivered
