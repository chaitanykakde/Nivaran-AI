import sys
from pathlib import Path
import httpx
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from citizen_email import send_email, status_message, EmailDeliveryError, dispatch_status_emails


def test_brevo_payload_and_provider_acknowledgement(monkeypatch):
    monkeypatch.setenv('BREVO_API_KEY','test-private-key')
    monkeypatch.setenv('BREVO_SENDER_EMAIL','verified@example.test')
    seen=[]
    def handle(request):
        seen.append(request)
        return httpx.Response(201,json={'messageId':'provider-id'})
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        assert send_email(recipient='citizen@example.test',subject='GRV status',text='Updated',event_id='stable-event-id',client=client)=='provider-id'
    import json
    body=json.loads(seen[0].content)
    assert body['headers']['IdempotencyKey']=='stable-event-id'
    assert body['to']==[{'email':'citizen@example.test'}]
    assert seen[0].headers['api-key']=='test-private-key'


@pytest.mark.parametrize('status',[400,401,429,500])
def test_brevo_failure_is_redacted_and_retryable(monkeypatch,status):
    monkeypatch.setenv('BREVO_API_KEY','private-key')
    monkeypatch.setenv('BREVO_SENDER_EMAIL','sender@example.test')
    with httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(status,text='secret private-key'))) as client:
        with pytest.raises(EmailDeliveryError) as err:
            send_email(recipient='test@example.test',subject='test',text='test',event_id='event',client=client)
        assert 'private-key' not in str(err.value)


def test_email_has_clickable_case_link_and_no_case_details(monkeypatch):
    monkeypatch.setenv('CITIZEN_PUBLIC_URL','https://citizen.example.test')
    subject,text=status_message('GRV-2026-000001','RESOLVED_PENDING_ACK')
    assert 'Awaiting your confirmation' in subject
    assert '?account_case=GRV-2026-000001' in text
    assert 'receipt_token=' not in text


class Result:
    def __init__(self,rows):self.rows=rows
    def fetchall(self):return self.rows
    def fetchone(self):return self.rows[0] if self.rows else None


class Connection:
    def __init__(self,account):self.account=account;self.queries=[]
    def execute(self,query,args):
        self.queries.append((query,args))
        if 'SELECT event_id' in query:return Result([('event','GRV-2026-000001',{'status':'CLOSED'},0)])
        if 'SELECT c.email' in query:return Result([self.account] if self.account else [])
        return Result([])


def test_unverified_or_anonymous_recipient_is_never_emailed(monkeypatch):
    monkeypatch.setenv('CITIZEN_PUBLIC_URL','https://citizen.example.test')
    def forbidden(**kwargs):raise AssertionError('Email must not be sent')
    for account in [None,('citizen@example.test',False,'CLOSED')]:
        assert dispatch_status_emails(Connection(account),sender=forbidden)==0


def test_outbox_marks_sent_only_after_provider_accepts(monkeypatch):
    monkeypatch.setenv('CITIZEN_PUBLIC_URL','https://citizen.example.test')
    conn=Connection(('citizen@example.test',True,'CLOSED'))
    def fail(**kwargs):raise EmailDeliveryError('retry')
    assert dispatch_status_emails(conn,sender=fail)==0
    assert not any("status='SENT'" in q for q,a in conn.queries)
    conn=Connection(('citizen@example.test',True,'CLOSED'))
    assert dispatch_status_emails(conn,sender=lambda **kwargs:'provider-id')==1
    assert any("status='SENT'" in q for q,a in conn.queries)


def test_stale_status_does_not_send_email():
    conn = Connection(('citizen@example.test', True, 'DISPUTED'))
    def forbidden(**kwargs):
        raise AssertionError('A stale resolution email must not be sent')
    assert dispatch_status_emails(conn, sender=forbidden) == 0
