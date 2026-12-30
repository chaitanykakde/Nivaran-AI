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


@pytest.mark.parametrize('level',['DUTY','SUPERVISOR','SENIOR'])
def test_each_level_can_work_but_cannot_cross_department_or_change_central_assignment(lab,monkeypatch,level):
    from main import app
    from test_workflow_strengthening import orders
    monkeypatch.setenv('OFFICER_JWT_SECRET','synthetic-roles-secret')
    monkeypatch.setenv('NIVARAN_AGENT_WORKFLOW','1')
    monkeypatch.setenv('NIVARAN_INCIDENT_DESKS','1')
    with lab() as db:
        gid,parent,source,other=orders(db)
        db.execute("UPDATE incident_work_orders SET status='ASSIGNED' WHERE id=%s",(source['id'],))
        work_id=str(source['id']);dept=source['department_id']
    client=TestClient(app)
    endpoint=f'/api/officer/work-orders/{work_id}'
    assert client.post(endpoint+'/accept',json={},headers=headers(level,'D002')).status_code==403
    valid=headers(level,dept)
    result=client.post(endpoint+'/accept',json={'assigned_crew_note':'Inspect the site with the assigned crew'},headers=valid)
    assert result.status_code==200,result.text
    assert result.json()['status']=='IN_PROGRESS'
    result=client.post(endpoint+'/interim-relief',json={'interim_relief_note':'Barricaded the damaged section while repair is arranged'},headers=valid)
    assert result.status_code==200,result.text
    result=client.post(f"/api/officer/incidents/{parent['incident_code']}/joint-work-order",
                       json={'departments':['D001','D002'],'instructions':'Should remain central only'},headers=valid)
    assert result.status_code==403,result.text
    with lab() as db:
        assert db.execute('SELECT status FROM incident_work_orders WHERE id=%s',(other['id'],)).fetchone()['status']=='VERIFIED_PASS'
        assert db.execute('SELECT count(*) n FROM incident_work_orders WHERE incident_id=%s',(parent['incident_id'],)).fetchone()['n']==2


def test_forward_preserves_existing_department_work_and_rejects_stale_or_protected_requests(lab,monkeypatch):
    from main import app
    from test_workflow_strengthening import orders
    from uuid import uuid4
    monkeypatch.setenv('OFFICER_JWT_SECRET','synthetic-roles-secret')
    with lab() as db:
        gid,parent,source,other=orders(db)
        expected=db.execute('SELECT id,status,task_key FROM incident_work_orders ORDER BY id').fetchall()
        # This fixture's V4 local route may differ from the work order's team.
        dept=state(db,gid)['department_id']
    client=TestClient(app);endpoint=f'/api/officer/escalations/{gid}/forward'
    payload={'request_id':str(uuid4()),'from_level':'DUTY','reason':'The deadline needs supervisor coordination'}
    result=client.post(endpoint,json=payload,headers=headers('DUTY',dept));assert result.status_code==200,result.text
    payload['request_id']=str(uuid4())
    assert client.post(endpoint,json=payload,headers=headers('DUTY',dept)).status_code==409
    with lab() as db:
        assert expected==db.execute('SELECT id,status,task_key FROM incident_work_orders ORDER BY id').fetchall()
        db.execute('UPDATE grievances SET identity_hiding=true WHERE grievance_id=%s',(gid,))
    payload['from_level']='SUPERVISOR'
    assert client.post(endpoint,json=payload,headers=headers('SUPERVISOR',dept)).status_code==403
