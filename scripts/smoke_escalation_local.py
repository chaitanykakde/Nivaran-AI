"""Synthetic end-to-end escalation demo; only the isolated phase4 local database.

Run with the launcher's saved local environment. Files a synthetic citizen report,
prepares a pending-ack resolution fixture (not an evidence test), disputes through
the real API, and advances only that report's timers with an injected clock.
No service date is changed; no real contacts or paid providers are used.
"""
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[1]
local = ROOT/'.local/phase4'
env = json.loads((local/'environment.json').read_text())
target = urlsplit(env['DATABASE_URL'])
if target.hostname not in {'127.0.0.1','localhost','::1'} or target.path!='/nivaran_phase4_local':
    raise SystemExit('Use only the isolated nivaran_phase4_local fixture database')
os.environ.update(env)
for folder in env['PYTHONPATH'].split(os.pathsep):
    sys.path.insert(0,folder)
from nivaran_db.conn import connect
from services.tools.escalation import scan, snapshot
from services.tools.escalation_notifications import dispatch

http = httpx.Client(base_url='http://127.0.0.1:8008',timeout=30)

def request(method,path,**kwargs):
    response = http.request(method,path,**kwargs)
    assert response.status_code==200,(path,response.status_code,response.text[:500])
    return response.json()


draft = request('POST','/api/intake/session/start',json={'channel':'WEB','message_id':str(uuid4()),
    'text':'Synthetic Phase 5 escalation verification. A pothole damages cars on the public road near Municipal School main entrance in Loha taluka.'})
base = '/api/intake/session/'+draft['draft_id']
params = {'stream_token':draft['stream_token']}
request('POST',base+'/policy-answers',params=params,json={'policy_answers':{'landmark':'Municipal School main entrance','access_blocked':False,'days_seen':3}})
request('POST',base+'/attachments/skip',params=params)
receipt = request('POST',base+'/confirm',params=params)
gid = receipt['grievance_id']
with connect() as db:
    db.row_factory=dict_row
    original = db.execute('SELECT submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
    # Prepare only the test resolution fixture; field/evidence approval is covered separately.
    db.execute("""UPDATE grievances SET status='RESOLVED_PENDING_ACK',resolution_actor='HUMAN_OFFICER',
                  resolution_text='Synthetic pending-ack fixture for escalation verification' WHERE grievance_id=%s""",(gid,))
request('POST',f'/api/grievances/{gid}/feedback',json={'decision':'DISPUTE','receipt_token':receipt['receipt_token'],
    'note':'Synthetic verification: the repair did not address the same pothole.'})
with connect() as db:
    db.row_factory=dict_row
    supervisor = snapshot(db,gid)
    assert supervisor['level']=='SUPERVISOR'
    assert scan(db,now=supervisor['level_started_at'],grievance_id=gid)==0
    assert scan(db,now=supervisor['level_due_at'],grievance_id=gid)==1
    senior = snapshot(db,gid)
    assert senior['level']=='SENIOR'
    assert scan(db,now=senior['level_due_at'],grievance_id=gid)==1
    assert scan(db,now=senior['level_due_at'],grievance_id=gid)==0
    dispatch(db)
    final = snapshot(db,gid)
    assert final['intervention_required']
    assert sum(event['kind']=='ADVANCED' for event in final['history'])==2
    assert original==db.execute('SELECT submitted_at,sla_due_at FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
    assert all(item['status']=='SENT' for item in final['notification_deliveries'])
private = request('POST',f'/api/grievances/{gid}/private-status',json={'receipt_token':receipt['receipt_token']})
assert private['escalation']['level']=='SENIOR' and private['escalation']['intervention_required']
assert not request('GET',f'/api/grievances/{gid}').get('escalation')
login = request('POST','/api/officer/login',json={'username':'superadmin','password':'nivaran_officer_dev_only'})
headers = {'Authorization':'Bearer '+login['token']}
assert request('GET','/api/officer/escalations/'+gid,headers=headers)['level']=='SENIOR'
assert any(item['grievance_id']==gid for item in request('GET','/api/officer/escalations/notifications',headers=headers)['notifications'])
result = {'passed':True,'grievance_id':gid,'transitions':2,'intervention_flags':1,'delivery':'IN_APP',
          'receipt_token':receipt['receipt_token']}
output = local/'escalation-smoke-result.json'
output.write_text(json.dumps(result));output.chmod(0o600)
print(f'PASS: {gid}; duty → supervisor → senior; one intervention flag; delivered in-app; original dates retained.')
