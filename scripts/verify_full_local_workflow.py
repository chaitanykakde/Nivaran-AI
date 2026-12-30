"""One synthetic V4 complaint, real local HTTP and workers, simulated deadlines.

Strictly limited to the existing disposable phase4 database. Models use explicit
fixtures: this verifies orchestration, permissions and persistence, not AI accuracy.
Only the background local worker is briefly paused to avoid racing fixtures.
"""
import importlib.util,json,os,signal,subprocess,sys,time
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4
from datetime import timedelta

ROOT=Path(__file__).resolve().parents[1];LOCAL=ROOT/'.local/phase4'
env=json.loads((LOCAL/'environment.json').read_text())
url=urlsplit(env['DATABASE_URL'])
if url.hostname not in {'127.0.0.1','localhost'} or url.path!='/nivaran_phase4_local':
    raise SystemExit('Only the isolated phase4 local database is supported')
os.environ.update(env)
for path in env['PYTHONPATH'].split(os.pathsep):sys.path.insert(0,path)
import httpx
from psycopg.rows import dict_row
from nivaran_db.conn import connect
from services.tools import escalation,escalation_notifications
from services.tools.policy import route


def load(name):
    folder=ROOT/'services'/name;sys.path.insert(0,str(folder))
    spec=importlib.util.spec_from_file_location('full_test_'+name,folder/'worker.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def main():
    pids=json.loads((LOCAL/'processes.json').read_text())
    try:os.killpg(pids['workers'],signal.SIGTERM)
    except ProcessLookupError:pass
    checks=[]
    def passed(label):checks.append(label);print('PASS '+label,flush=True)
    try:
        enrich=load('enrichment-worker');judge=load('judge-worker');planner=load('planner-worker')
        with httpx.Client(base_url='http://127.0.0.1:8008',timeout=30) as http:
            def call(method,path,status=200,**kwargs):
                r=http.request(method,path,**kwargs)
                assert r.status_code==status,(path,r.status_code,r.text[:600])
                return r.json()
            def login(user,password):
                data=call('POST','/api/officer/login',json={'username':user,'password':password})
                return {'Authorization':'Bearer '+data['token']}
            central=login('resolver','nivaran_officer_dev_only')
            capability=uuid4().hex+uuid4().hex
            draft=call('POST','/api/intake/session/start',json={'channel':'WEB','message_id':str(uuid4()),
                'draft_access_token':capability,'text':f'Synthetic acceptance {uuid4().hex[:8]}. Water supply is irregular at Municipal School main entrance in Loha taluka. Please restore the scheduled water supply.'})
            assert draft['draft_card']['category_id']=='C004' and draft['policy_version']=='V4'
            path='/api/intake/session/'+draft['draft_id'];auth={'Authorization':'Bearer '+draft['stream_token']}
            call('POST',path+'/policy-answers',headers=auth,json={'policy_answers':{'impact':'street','landmark':'Municipal School main entrance'}})
            reviewed=call('POST',path+'/attachments/skip',headers=auth)
            assert reviewed['status']=='AWAITING_CONFIRM',reviewed.get('questions')
            recovery=uuid4().hex+uuid4().hex
            receipt=call('POST',path+'/submit',headers=auth,json={'recovery_token':recovery})
            repeated=call('POST',path+'/submit',headers=auth,json={'recovery_token':recovery})
            assert receipt['grievance_id']==repeated['grievance_id']
            gid=receipt['grievance_id'];private={'receipt_token':receipt['receipt_token']}
            passed('Intake agent classified C004, V4 questions answered, confirmation retry returned one reference')
            enrich.process_local_submissions()
            with connect() as db:
                db.row_factory=dict_row
                g=db.execute('SELECT * FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
                iid=g['incident_id'];department=g['responsible_department_id']
                parent=db.execute('SELECT * FROM incidents WHERE incident_id=%s FOR UPDATE',(iid,)).fetchone()
                if parent['routing_lane'] not in ('AI_LANE','HUMAN_QUEUE') or parent['status']=='OPEN':route(db,parent)
                original=db.execute('SELECT submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
                code=parent['incident_code']
            passed('Real enrichment and active policy selected executing department '+department)
            base='/api/officer/incidents/'+code
            with connect() as db:
                db.row_factory=dict_row
                lane=db.execute('SELECT routing_lane FROM incidents WHERE incident_id=%s',(iid,)).fetchone()['routing_lane']
            if lane=='AI_LANE':
                original_claim=planner.claim
                planner.claim=lambda db,event_type:original_claim(db,event_type,aggregate_id=str(iid))
                assert planner.run_once(fixture={'plan_summary':'Request human coordination','confidence':1,'reason_code':'ACCEPTANCE_REVIEW',
                    'verification_brief':None,'tool_calls':[{'tool':'handoff_to_human','reason_code':'ACCEPTANCE_REVIEW','draft_brief':'Addressal review for synthetic workflow acceptance.'}]})
            created=call('POST',base+'/dispatch',headers=central,json={'department_id':department,'instructions':'Restore scheduled water supply; document valve inspection and a pressure test.'})
            work_id=created['orders'][0]['id'];work='/api/officer/work-orders/'+work_id
            secrets=json.loads((LOCAL/'department-credentials.json').read_text())
            accounts={r['username']:r['password'] for r in secrets}
            staff={}
            for level,prefix in [('DUTY','officer'),('SUPERVISOR','supervisor'),('SENIOR','senior')]:
                user=prefix+'.'+department.lower();staff[level]=login(user,accounts.get(user,'nivaran_officer_dev_only'))
            call('POST',work+'/accept',headers=staff['DUTY'],json={'assigned_crew_note':'Duty officer assigned the inspection crew'})
            passed('Addressal dispatched one work order; actual department Duty login accepted it')
            for previous,target in [('DUTY','SUPERVISOR'),('SUPERVISOR','SENIOR'),('SENIOR','SENIOR')]:
                with connect() as db:
                    db.row_factory=dict_row
                    state=escalation.snapshot(db,gid);due=state['level_due_at']
                    assert state['level']==previous
                    assert escalation.scan(db,now=due-timedelta(microseconds=1),grievance_id=gid)==0
                    assert escalation.scan(db,now=due,grievance_id=gid)==1
                    assert escalation.scan(db,now=due,grievance_id=gid)==0
                    escalation_notifications.dispatch(db)
                    after=escalation.snapshot(db,gid)
                    assert after['level']==target
                    assert original==db.execute('SELECT submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
                if previous!='SENIOR':
                    updates=call('GET','/api/officer/escalations/notifications',headers=staff[target])['notifications']
                    assert any(n['grievance_id']==gid and n['level']==target for n in updates)
                    call('POST',work+'/interim-relief',headers=staff[target],json={'interim_relief_note':target+' coordinated alternate supply while repair proceeds'})
                else:
                    assert after['intervention_required']
                    updates=call('GET','/api/officer/escalations/notifications',headers=central)['notifications']
                    assert any(n['grievance_id']==gid and n['kind']=='INTERVENTION_REQUIRED' for n in updates)
                passed('Missed '+previous+' deadline: '+('Addressal intervention' if previous=='SENIOR' else target)+' notified; repeat trigger ignored; original dates preserved')
            completed=call('POST',work+'/complete',headers=staff['SENIOR'],json={'completion_note':'Inspected and reopened the supply valve. Pressure tested the line for 15 minutes and confirmed scheduled supply restored at the school entrance.'})
            assert completed['status']=='PENDING_VERIFICATION'
            original_claim=judge.claim
            judge.claim=lambda db,event_type:original_claim(db,event_type,aggregate_id=str(iid))
            assert judge.run_once(fixture={'verdict':'PASS','confidence':.98,'matched_items':['assigned-work'],'mismatch_reason':None})
            view=call('GET',work,headers=staff['SENIOR'])
            assert next(o for o in view['orders'] if o['id']==work_id)['status']=='VERIFIED_PASS'
            call('POST',base+'/approve-resolve',headers=central,json={'completion_note':'Addressal reviewed the documented inspection and pressure test after intervention.'})
            pending=call('POST',f'/api/grievances/{gid}/private-status',json=private)
            assert pending['status']=='RESOLVED_PENDING_ACK'
            passed('Senior submitted work note; real judge worker applied fixture; Addressal approved; awaiting citizen')
            call('POST',f'/api/grievances/{gid}/feedback',json={**private,'decision':'CONFIRM'})
            final=call('POST',f'/api/grievances/{gid}/private-status',json=private)
            assert final['status']=='CLOSED'
            public=call('GET',f'/api/grievances/{gid}')
            assert not public.get('escalation') and not public.get('policy_answers')
            with connect() as db:
                db.row_factory=dict_row
                assert db.execute('SELECT count(*) n FROM grievances WHERE draft_id=%s',(draft['draft_id'],)).fetchone()['n']==1
                assert db.execute('SELECT count(*) n FROM incident_work_orders WHERE incident_id=%s',(iid,)).fetchone()['n']==1
                assert original==db.execute('SELECT submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
            passed('Citizen confirmed closure; same grievance and work order; private data absent from public result')
            output=LOCAL/'full-workflow-result.json'
            output.write_text(json.dumps({'passed':True,'grievance_id':gid,'incident_code':code,'department':department,'checks':checks,
                'models':'offline explicit fixtures','deadlines':'injected clock; original submission and deadlines unchanged'},indent=2))
            print('VERIFIED '+gid+' '+code,flush=True)
    finally:
        with (LOCAL/'workers.log').open('a') as log:
            child=subprocess.Popen([str(ROOT/'.venv/bin/python'),str(ROOT/'scripts/run_policy_local.py'),'--worker'],env=env,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        pids['workers']=child.pid;(LOCAL/'processes.json').write_text(json.dumps(pids))

if __name__=='__main__':main()
