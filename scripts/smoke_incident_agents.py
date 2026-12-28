import importlib.util
import os
import sys
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from urllib.parse import urlsplit

import httpx
from PIL import Image
from psycopg.rows import dict_row
from nivaran_db.conn import connect
from services.tools.sla import scan_orders

def load(name):
    root=Path.cwd()/'services'/name
    sys.path.insert(0,str(root))
    spec=importlib.util.spec_from_file_location(name,root/'worker.py')
    result=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result

dsn = urlsplit(os.environ["DATABASE_URL"])
if dsn.hostname not in {"127.0.0.1","localhost","::1"} or dsn.path != "/nivaran_desk":
    raise SystemExit("Use the isolated local nivaran_desk fixture database")
if os.getenv("STORAGE_BACKEND") != "local":
    raise SystemExit("Use local fixture storage")
enrich=load('enrichment-worker')
route=load('routing-worker')
planner=load('planner-worker')
judge=load('judge-worker')
http=httpx.Client(base_url=os.getenv('NIVARAN_SMOKE_URL','http://127.0.0.1:8000'),timeout=15)
def call(method,path,expected=200,**kwargs):
    response=http.request(method,path,**kwargs)
    assert response.status_code==expected,(path,response.status_code,response.text)
    return response.json()
def officer(username):
    return {"Authorization":"Bearer "+call('POST','/api/officer/login',json={
        'username':username,'password':'nivaran_officer_dev_only'})['token']}
def file_case():
    draft=call('POST','/api/intake/session/start',json={'channel':'WEB','message_id':str(uuid4()),
        'text':f'Synthetic QA {uuid4().hex[:10]}. A water pipeline is leaking near the municipal bus depot main entrance, {os.getenv("NIVARAN_SMOKE_TALUKA","Loha")} taluka. The leak damaged the public road outside the market.'})
    path=f"/api/intake/session/{draft['draft_id']}"
    params={'stream_token':draft['stream_token']}
    if draft['status']=='NEEDS_INFO':
        draft=call('POST',path+'/reply',params=params,json={'message_id':str(uuid4()),'text':'Skip'})
    assert draft['status']=='AWAITING_CONFIRM',draft.get('questions')
    return call('POST',path+'/confirm',params=params)

scenario = os.getenv("NIVARAN_SMOKE_SCENARIO","success")
result=file_case()
gid=result['grievance_id']
assert enrich.process_local_submissions()
with connect() as db:
    db.row_factory=dict_row
    row=db.execute('SELECT incident_id,context_health,category_id,responsible_department_id,secondary_category_ids FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
    print('Enriched',row)
    road=db.execute("SELECT category_id FROM category_master WHERE responsible_department_id='D001' ORDER BY category_id LIMIT 1").fetchone()['category_id']
    water=db.execute("SELECT category_id FROM category_master WHERE responsible_department_id='D002' ORDER BY category_id LIMIT 1").fetchone()['category_id']
    assert road in row['secondary_category_ids'], row
    event=db.execute("SELECT event_id,payload FROM outbox_events WHERE aggregate_id=%s AND event_type='ROUTE_READY'",(gid,)).fetchone()
    route._route_rows(db,[(event['event_id'],event['payload'])])
    incident=db.execute('SELECT incident_code,routing_lane FROM incidents WHERE incident_id=%s',(row['incident_id'],)).fetchone()
    assert incident['routing_lane']=='AI_LANE',incident
first='D002'
second='D001'
brief={'expected_solution':'Both departments verify their assigned field repairs.','requires_visual_proof':True,
       'department_checklists':{dept:[{'id':'repair','requirement':'Repair is visible','evidence_kind':'VISUAL'}] for dept in (first,second)}}
fixture={'plan_summary':'Coordinate the water and road work','confidence':.97,'reason_code':'JOINT',
         'verification_brief':brief,'tool_calls':[{'tool':'open_joint_work_order','tasks':[
             {'department_id':first,'instructions':'Repair first defect'},
             {'department_id':second,'instructions':'Repair remaining defect','depends_on_department_ids':[first]}]}]}
assert planner.run_once(fixture=fixture)
with connect() as db:
    db.row_factory=dict_row
    orders={r['department_id']:r['id'] for r in db.execute("SELECT id,department_id FROM incident_work_orders WHERE incident_id=%s",(row['incident_id'],))}
    assert set(orders)=={first,second},orders
    db.execute("UPDATE incident_work_orders SET due_at=now()+interval '30 minutes' WHERE incident_id=%s",(row['incident_id'],))
    scan_orders(db,limit=500)
    assert db.execute("SELECT count(*) AS n FROM sla_alert_log WHERE work_order_id=ANY(%s)",(list(orders.values()),)).fetchone()['n']==4
    scan_orders(db,limit=500)
    assert db.execute("SELECT count(*) AS n FROM sla_alert_log WHERE work_order_id=ANY(%s)",(list(orders.values()),)).fetchone()['n']==4
base='/api/officer/work-orders/'
headers={dept:officer('officer.'+dept.lower()) for dept in orders}
call('POST',base+str(orders[second])+'/accept',409,headers=headers[second],json={})
call('GET',base+str(orders[second]),403,headers=headers[first])
if scenario == "revision":
    path=base+str(orders[first])
    call('POST',path+'/accept',headers=headers[first],json={})
    for attempt in (1,2):
        assert call('POST',path+'/complete',headers=headers[first],json={
            'completion_note':'Synthetic incomplete repair note'})['status']=='PENDING_VERIFICATION'
        assert judge.run_once(fixture={'verdict':'REVISION_REQUESTED','confidence':.96,
            'matched_items':[],'mismatch_reason':'The note does not document the repair.'})
        work=call('GET',path,headers=headers[first])['orders'][0]
        assert work['status']=='REVISION_REQUESTED' and work['verification_attempts']==attempt,work
    call('POST',path+'/complete',headers=headers[first],json={
        'completion_note':'Repaired the defect and confirmed normal service in a field test.'})
    assert judge.run_once(fixture={'verdict':'PASS','confidence':.98,'matched_items':['repair'],'mismatch_reason':None})
    assert call('GET',path,headers=headers[first])['orders'][0]['status']=='VERIFIED_PASS'
    print('PASS corrected completion note after two evidence-based revision requests',gid)
    raise SystemExit(0)
for index,dept in enumerate((first,second)):
    path=base+str(orders[dept])
    call('POST',path+'/accept',headers=headers[dept],json={})
    out=BytesIO()
    Image.new('RGB',(96,96),(30+index*30,80,140)).save(out,'PNG')
    call('POST',path+'/atr-proof',headers=headers[dept],files={'file':('proof.png',out.getvalue(),'image/png')})
    submitted=call('POST',path+'/complete',headers=headers[dept],json={'completion_note':'Synthetic repair evidence provided'})
    assert submitted['status']=='PENDING_VERIFICATION'
    assert judge.run_once(fixture={'verdict':'PASS','confidence':.98,'matched_items':['repair'],'mismatch_reason':None})
    auto = os.getenv("NIVARAN_AUTONOMOUS_WORK_ORDER_CLOSURE") == "1"
    incident_path = f"/api/officer/incidents/{incident['incident_code']}"
    detail=call('GET',incident_path,headers=officer('resolver'))['incident']
    final_status = 'RESOLVED_PENDING_ACK' if auto else 'READY_FOR_CENTRAL_APPROVAL'
    assert detail['status']==('WAITING_ON_DEPT' if index==0 else final_status),detail['status']
    if index==1 and not auto:
        call('POST',incident_path+'/approve-resolve',headers=officer('resolver'),
             json={'completion_note':'Addressal reviewed both synthetic department orders.'})
receipt={'receipt_token':result['receipt_token']}
assert call('POST',f'/api/grievances/{gid}/private-status',json=receipt)['status']=='RESOLVED_PENDING_ACK'
assert call('POST',f'/api/grievances/{gid}/feedback',json={**receipt,'decision':'CONFIRM'})['status']=='CLOSED'
print('PASS intake → enrichment → policy → planner → joint dependencies → SLA dedupe → two judge passes → citizen ack', gid,incident['incident_code'])
