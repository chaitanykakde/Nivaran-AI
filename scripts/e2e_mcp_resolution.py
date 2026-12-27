#!/usr/bin/env python3
"""Opt-in full-stack staging acceptance against the existing PostgreSQL server.

Creates an isolated, uniquely named staging schema, runs actual migrations/seed,
API/MCP OAuth, routing/resolution and real Brevo delivery, then removes ONLY that
schema. No public-schema case is created. Secrets never enter the report.
Run in a disposable backend container with the official MCP SDK installed.
"""
from __future__ import annotations
import asyncio,base64,hashlib,importlib.util,json,os,re,secrets,sys,time,uuid
from pathlib import Path
from urllib.parse import parse_qs,urlparse,unquote
import httpx,psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

ROOT=Path(__file__).resolve().parents[1]
SCHEMA='nivaran_e2e_'+uuid.uuid4().hex[:12]
REPORT={'schema':SCHEMA,'steps':[],'emails':[],'production_untouched':False}
ORIGINAL_DSN=os.environ.get('DATABASE_URL','').replace('postgresql+psycopg://','postgresql://')


def step(name,**data):
    REPORT['steps'].append({'step':name,**data})
    print(json.dumps(REPORT['steps'][-1]),flush=True)


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
    return module


def setup():
    if os.getenv('NIVARAN_E2E_EXECUTE')!='1':raise RuntimeError('Explicit NIVARAN_E2E_EXECUTE=1 is required')
    if not ORIGINAL_DSN or not os.getenv('BREVO_API_KEY'):raise RuntimeError('Database and Brevo runtime configuration required')
    with psycopg.connect(ORIGINAL_DSN) as conn:
        REPORT['production_before']=conn.execute('SELECT count(*) FROM public.grievances').fetchone()[0]
        conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(SCHEMA)))
    dsn=make_conninfo(ORIGINAL_DSN,options=f'-csearch_path={SCHEMA},public')
    os.environ.update(DATABASE_URL=dsn,CATALOG_DATABASE_URL=dsn,PGBOUNCER='0',NIVARAN_DB_PERSIST='1',
        NIVARAN_ALLOW_INMEMORY='0',NIVARAN_USE_AGENT='0',LLM_PROVIDER='mock',EMBEDDING_PROVIDER='mock',
        EMBEDDING_REQUIRE_NEURAL='0',WORKER_SQS_ENABLED='0',SEED_INCLUDE_HISTORY='0',
        REDIS_URL='redis://mcp-redis:6379/9',MCP_REDIS_URL='redis://mcp-redis:6379/9',
        MCP_BACKEND_URL='http://backend.test',MCP_PUBLIC_URL='https://staging.test/mcp',
        MCP_ALLOWED_HOSTS='["staging.test"]',MCP_CONFIRMATION_SECRET=secrets.token_urlsafe(48),
        MCP_SERVICE_TOKEN='',CITIZEN_JWT_SECRET=secrets.token_urlsafe(48),OFFICER_JWT_SECRET=secrets.token_urlsafe(48),
        OFFICER_SEED_PASSWORD=secrets.token_urlsafe(32),CITIZEN_EMAIL_ENABLED='1',RATE_LIMIT_PER_MIN='1000')
    for key in list(os.environ):
        if key.startswith(('SQS_','NIVARAN_SQS','DEEPSEEK_','GEMINI_API_KEY','GOOGLE_API_KEY')):os.environ.pop(key,None)
    for part in ['packages/contracts','packages/catalog','packages/db','packages/resolution','packages/seed-data',
                 'services/workers','services/resolution-worker','services/enrichment-worker','services/routing-worker',
                 'services/api','municipal-grievance-mcp']:
        sys.path.insert(0,str(ROOT/part))
    with psycopg.connect(dsn) as conn:
        assert conn.execute('SELECT current_schema()').fetchone()[0]==SCHEMA
        for path in sorted((ROOT/'packages/seed-data/sql').glob('*.sql')):
            if not path.name.startswith(('99-','.')):
                REPORT['operation']='migration:'+path.name
                migration=path.read_text()
                # Staging must not grant privileges on the production public schema.
                if path.name=='44-officer-accounts.sql':
                    migration=migration.split('-- Read-only role for Super Admin analytics.')[0]
                conn.execute(migration)
    seeder=load('staging_seed','packages/seed-data/seed.py')
    REPORT['operation']='seed_catalogs'
    seeder.seed_database(ROOT/'packages/seed-data/fixtures',dsn)
    step('isolated_postgres_schema_seeded',history_seeded=False)


async def run():
    from main import app as backend
    import citizen_email
    from app.server import mcp,api as backend_api,redis
    from app.main import IngressGuard
    from citizen_email import dispatch_status_emails
    sent=[];original_send=citizen_email.send_email
    def capture_send(**kwargs):
        kwargs['subject']='[STAGING E2E] '+kwargs['subject']
        message_id=original_send(**kwargs)
        sent.append({'message_id':message_id,'subject':kwargs['subject'],'text':kwargs['text']})
        REPORT['emails'].append({'message_id':message_id,'subject':kwargs['subject']})
        return message_id
    citizen_email.send_email=capture_send
    backend_api.transport=httpx.ASGITransport(app=backend)
    assert redis.connection_pool.connection_kwargs.get('db')==9
    await redis.flushdb()  # Dedicated, explicitly selected staging DB 9 only.
    http_app=IngressGuard(mcp.streamable_http_app())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=backend),base_url='http://backend.test',timeout=60) as client:
        async def request(method,path,token=None,body=None):
            response=await client.request(method,path,headers={'Authorization':'Bearer '+token} if token else {},json=body)
            if response.status_code>=300:raise RuntimeError(f'Backend {method} {path} HTTP {response.status_code}')
            return response.json()
        email=os.environ['BREVO_SENDER_EMAIL'];password=secrets.token_urlsafe(24)+'7a'
        signup=await request('POST','/api/citizen/signup',body={'email':email,'password':password})
        verification=next(x for x in sent if 'Verify your Nivaran' in x['subject'])
        verification_token=unquote(re.search(r'verify_email=([^\s]+)',verification['text']).group(1))
        step('citizen_signup_and_verification_email_accepted')
        async with mcp.session_manager.run():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=http_app),base_url='https://staging.test',follow_redirects=False,timeout=60) as ai:
                registration=await ai.post('/register',json={'client_name':'Staging E2E','redirect_uris':['https://client.test/callback'],
                    'token_endpoint_auth_method':'none','scope':'reference intake status feedback',
                    'grant_types':['authorization_code','refresh_token'],'response_types':['code']})
                assert registration.status_code==201
                client_id=registration.json()['client_id'];verifier=secrets.token_urlsafe(48)
                challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
                response=await ai.get('/authorize',params={'client_id':client_id,'redirect_uri':'https://client.test/callback',
                    'response_type':'code','scope':'reference intake status feedback','state':'staging-flow-state',
                    'code_challenge':challenge,'code_challenge_method':'S256','resource':'https://staging.test/mcp'})
                assert response.status_code==302
                form=await ai.get(response.headers['location'])
                csrf=re.search(r'name="csrf" value="([^"]+)"',form.text).group(1)
                consent=await ai.post(str(form.url),data={'csrf':csrf,'email':email,'password':password})
                assert consent.status_code==303
                code=parse_qs(urlparse(consent.headers['location']).query)['code'][0]
                token_response=await ai.post('/token',data={'client_id':client_id,'grant_type':'authorization_code',
                    'code':code,'code_verifier':verifier,'redirect_uri':'https://client.test/callback','resource':'https://staging.test/mcp'})
                assert token_response.status_code==200
                access=token_response.json()['access_token']
                step('oauth_login_pkce_and_account_connection_passed')
                rpc_id=0
                async def tool(name,arguments=None,expect_error=False):
                    nonlocal rpc_id
                    REPORT['operation']='tool:'+name
                    rpc_id+=1
                    response=await ai.post('/mcp',headers={'Authorization':'Bearer '+access,'Accept':'application/json, text/event-stream'},
                        json={'jsonrpc':'2.0','id':rpc_id,'method':'tools/call','params':{'name':name,'arguments':arguments or {}}})
                    assert response.status_code==200
                    result=response.json()['result']
                    if expect_error:
                        assert result.get('isError');return result
                    if result.get('isError'):raise RuntimeError('MCP tool failed: '+name+' '+str(result.get('content',[]))[:300])
                    value=result.get('structuredContent')
                    if value is None:value=json.loads(next(x['text'] for x in result['content'] if x['type']=='text'))
                    return value.get('result',value) if isinstance(value,dict) else value
                await tool('get_departments');await tool('get_locations')
                draft=await tool('prepare_grievance',{'complaint':{'text':'A water pipeline is leaking at Shivaji Chowk main market in Nanded taluka.','message_id':str(uuid.uuid4()),'language_code':'en'}})
                capability=draft['stream_token']
                for _ in range(3):
                    if draft['status']=='AWAITING_CONFIRM':break
                    draft=await tool('reply_to_grievance',{'draft_id':draft['draft_id'],'stream_token':capability,
                        'message_id':str(uuid.uuid4()),'text':'Shivaji Chowk main market, Nanded taluka. Skip photos.'})
                assert draft['status']=='AWAITING_CONFIRM'
                args={'draft_id':draft['draft_id'],'stream_token':capability,'confirmation_ticket':draft['confirmation_ticket']}
                await tool('create_grievance',{**args,'citizen_confirmed':False},expect_error=True)
                created=await tool('create_grievance',{**args,'citizen_confirmed':True});gid=created['grievance_id']
                assert (await tool('get_grievance_status',{'grievance_id':gid}))['status']=='SUBMITTED'
                await tool('create_grievance',{**args,'citizen_confirmed':True},expect_error=True)
                step('mcp_registration_confirmation_duplicate_guard_and_status',grievance_id=gid)
                def dispatch():
                    with psycopg.connect(os.environ['DATABASE_URL']) as conn:
                        count=dispatch_status_emails(conn,sender=capture_send)
                    return count
                assert dispatch()==0
                await request('POST','/api/citizen/verify-email/confirm',body={'token':verification_token})
                assert dispatch()==1
                step('verification_immediately_releases_queued_registration_email')
                enrichment=load('staging_enrichment','services/enrichment-worker/worker.py')
                with psycopg.connect(os.environ['DATABASE_URL']) as conn:
                    event=conn.execute("SELECT payload FROM outbox_events WHERE event_type='grievance.submitted' AND aggregate_id=%s",(gid,)).fetchone()[0]
                enrichment.handle_message_body(json.dumps(event),str(uuid.uuid4()))
                routing=load('staging_routing','services/routing-worker/worker.py')
                with psycopg.connect(os.environ['DATABASE_URL']) as conn:
                    rows=conn.execute("SELECT event_id,payload FROM outbox_events WHERE event_type='ROUTE_READY' AND status='PENDING'").fetchall()
                    assert routing._route_rows(conn,rows)>=1
                resolution=load('staging_resolution','services/resolution-worker/worker.py')
                outcome=resolution.resolve_grievance(gid);assert outcome and outcome['task_id']
                step('enrichment_routing_and_resolution_worker_created_work_order',task_id=outcome['task_id'])
                department=created['responsible_department_id']
                officer=await request('POST','/api/officer/login',body={'username':'officer.'+department.lower(),'password':os.environ['OFFICER_SEED_PASSWORD']})
                officer_token=officer['token'];task_id=outcome['task_id']
                await request('POST',f'/api/officer/tasks/{task_id}/status',officer_token,{'status':'in_progress','notes':'Synthetic staging inspection only.'})
                await request('POST',f'/api/officer/tasks/{task_id}/status',officer_token,{'status':'done','notes':'Synthetic staging repair complete; no physical work claimed.'})
                assert (await tool('get_grievance_status',{'grievance_id':gid}))['status']=='RESOLVED_PENDING_ACK'
                dispatch()
                await tool('submit_grievance_feedback',{'grievance_id':gid,'decision':'DISPUTE','citizen_confirmed':False},expect_error=True)
                disputed=await tool('submit_grievance_feedback',{'grievance_id':gid,'decision':'DISPUTE','citizen_confirmed':True})
                assert disputed['status']=='DISPUTED'
                dispatch()
                await request('POST',f'/api/officer/grievances/{gid}/reopen',officer_token,{})
                await request('POST',f'/api/officer/grievances/{gid}/resolve',officer_token,{'resolution_text':'Second synthetic staging repair verified for acceptance testing.'})
                closed=await tool('submit_grievance_feedback',{'grievance_id':gid,'decision':'CONFIRM','citizen_confirmed':True})
                assert closed['status']=='CLOSED'
                dispatch()
                assert (await tool('get_grievance_status',{'grievance_id':gid}))['status']=='CLOSED'
                step('officer_completion_citizen_dispute_reopen_and_final_confirmation_passed',final_status='CLOSED')
                with psycopg.connect(os.environ['DATABASE_URL']) as conn:
                    statuses=[x[0]['status'] for x in conn.execute("SELECT payload FROM outbox_events WHERE event_type='CITIZEN_EMAIL' AND status='SENT' ORDER BY created_at").fetchall()]
                assert {'SUBMITTED','WAITING_ON_DEPT','RESOLVED_PENDING_ACK','DISPUTED','CLOSED'}.issubset(statuses)
                step('all_expected_status_email_events_accepted',statuses=statuses)
    # Provider-side delivery evidence, limited to message IDs generated by this run.
    async with httpx.AsyncClient(timeout=20) as client:
        for message in REPORT['emails']:
            response=await client.get('https://api.brevo.com/v3/smtp/statistics/events',
                headers={'api-key':os.environ['BREVO_API_KEY']},params={'messageId':message['message_id'],'limit':20})
            if response.status_code==200:message['provider_events']=sorted({e['event'] for e in response.json().get('events',[])})
    await redis.flushdb();await redis.aclose()


def main():
    try:
        setup();asyncio.run(run());REPORT['passed']=True
    except Exception as exc:
        REPORT['passed']=False;REPORT['failure_type']=type(exc).__name__
        if isinstance(exc,psycopg.Error):
            REPORT['database_error']={name:getattr(exc.diag,name,None) for name in ['schema_name','table_name','constraint_name']}
            print(json.dumps({'operation':REPORT.get('operation'),'database_error':REPORT['database_error']}),flush=True)
        # Avoid printing database connection strings or credentials from driver errors.
        if isinstance(exc,RuntimeError) and 'postgres' not in str(exc).lower():
            REPORT['failure']=str(exc)[:400]
        def leaves(error):
            if isinstance(error,BaseExceptionGroup):
                return [item for child in error.exceptions for item in leaves(child)]
            item={'type':type(error).__name__}
            if isinstance(error,(RuntimeError,AssertionError)):
                item['message']=str(error)[:350]
            return [item]
        REPORT['failure_details']=leaves(exc)
        print(json.dumps({'operation':REPORT.get('operation'),'failure_details':REPORT['failure_details']}),flush=True)
        step('acceptance_run_failed',error_type=type(exc).__name__)
    finally:
        if ORIGINAL_DSN:
            with psycopg.connect(ORIGINAL_DSN) as conn:
                REPORT['production_after']=conn.execute('SELECT count(*) FROM public.grievances').fetchone()[0]
                REPORT['production_untouched']=REPORT.get('production_before')==REPORT['production_after']
                if re.fullmatch(r'nivaran_e2e_[0-9a-f]{12}',SCHEMA):
                    conn.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(SCHEMA)))
        destination=Path(os.getenv('NIVARAN_E2E_REPORT','/tmp/nivaran-e2e-report.json'))
        destination.write_text(json.dumps(REPORT,indent=2));destination.chmod(0o600)
        print(json.dumps({'passed':REPORT.get('passed'), 'production_untouched':REPORT['production_untouched'],
                          'report':str(destination),'steps':len(REPORT['steps']),'emails':len(REPORT['emails'])}),flush=True)
    return 0 if REPORT.get('passed') and REPORT['production_untouched'] else 1


if __name__=='__main__':raise SystemExit(main())
