"""Real accounts preserve department permissions and the escalation timeline."""
import pytest
from fastapi.testclient import TestClient
from guards.officer_auth import OfficerPrincipal,issue_token,parse_token,authenticate
from services.tools.department_staffing import provision
from services.tools import escalation as ladder, escalation_notifications as inbox
from test_escalation import lab,case,state,T0
from test_policy_runtime import runtime


def headers(level,dept='D021'):
    return {'Authorization':'Bearer '+issue_token(OfficerPrincipal('test-'+level,'test', 'OFFICER',dept,None,False,level))}


def test_accounts_login_keep_existing_permissions_and_repeat_does_not_reset_password(lab,monkeypatch):
    monkeypatch.setenv('NIVARAN_DB_PERSIST','1')
    monkeypatch.setenv('OFFICER_JWT_SECRET','synthetic-roles-secret')
    with lab() as db:
        issued=provision(db,'D021')
        assert len(issued)==3
        assert provision(db,'D021')==[]
        assert db.execute("SELECT count(*) n FROM escalation_owners WHERE department_id='D021' AND user_id IS NOT NULL").fetchone()['n']==3
    for account in issued:
        p=authenticate(account['username'],account['password'])
        assert p.role=='OFFICER' and p.department_id=='D021'
        assert p.department_level==account['department_level']
        assert parse_token(issue_token(p))==p
        from domain.incident_desk import department,central
        department(p)
        from fastapi import HTTPException
        with pytest.raises(HTTPException):central(p)


def test_forward_once_scopes_inbox_and_preserves_work_orders(lab,monkeypatch):
    from main import app
    monkeypatch.setenv('OFFICER_JWT_SECRET','synthetic-roles-secret')
    with lab() as db:
        gid,initial=case(db)
        dept=initial['department_id']
        provision(db,dept)
        original=db.execute('SELECT submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
    client=TestClient(app);url=f'/api/officer/escalations/{gid}/forward'
    from uuid import uuid4
    payload={'request_id':str(uuid4()),'from_level':'DUTY','reason':'Field repair requires additional department coordination'}
    assert client.post(url,json=payload,headers=headers('DUTY','D002')).status_code==403
    assert client.post(url,json=payload,headers=headers('SUPERVISOR',dept)).status_code==409
    r=client.post(url,json=payload,headers=headers('DUTY',dept));assert r.status_code==200,r.text
    assert client.post(url,json=payload,headers=headers('DUTY',dept)).json()['already_processed']
    with lab() as db:
        assert state(db,gid)['level']=='SUPERVISOR'
        assert db.execute('SELECT submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()==original
        inbox.dispatch(db)
    root='/api/officer/escalations/notifications'
    duty=client.get(root,headers=headers('DUTY',dept)).json()['notifications']
    supervisor=client.get(root,headers=headers('SUPERVISOR',dept)).json()['notifications']
    assert not any(n['level']=='SUPERVISOR' for n in duty)
    assert any(n['grievance_id']==gid and n['level']=='SUPERVISOR' for n in supervisor)
    for previous,next_level in [('SUPERVISOR','SENIOR'),('SENIOR','SENIOR')]:
        payload.update(request_id=str(uuid4()),from_level=previous)
        r=client.post(url,json=payload,headers=headers(previous,dept));assert r.status_code==200,r.text
    with lab() as db:
        assert state(db,gid)['intervention_required']
        inbox.dispatch(db)
    central={'Authorization':'Bearer '+issue_token(OfficerPrincipal('central','resolver','RESOLVING_OFFICER',None,None,False))}
    notices=client.get(root,headers=central).json()['notifications']
    assert any(n['kind']=='INTERVENTION_REQUIRED' and n['grievance_id']==gid for n in notices)
