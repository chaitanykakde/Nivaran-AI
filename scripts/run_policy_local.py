"""Run the policy-enabled browser stack on an already migrated loopback DB.

Usage: .venv/bin/python scripts/run_policy_local.py --database-url postgresql://...
Restart/stop: use --restart / --stop. Local state and secrets stay in .local/phase4.
Offline planner jobs hand off to a person; the fixture judge never approves work.
"""
import argparse
import importlib.util
import json
import logging
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import time
from urllib.parse import urlsplit
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / '.local/phase4'


def worker():
    def load(name):
        folder = ROOT/'services'/name
        sys.path.insert(0,str(folder))
        spec = importlib.util.spec_from_file_location(name,folder/'worker.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    enrichment, routing, planner, judge = [load(name) for name in
        ('enrichment-worker','routing-worker','planner-worker','judge-worker')]
    handoff = {'plan_summary':'Local offline review','confidence':1,'reason_code':'LOCAL_OFFLINE_REVIEW',
        'verification_brief':None,'tool_calls':[{'tool':'handoff_to_human','reason_code':'LOCAL_OFFLINE_REVIEW',
        'draft_brief':'Offline local mode. An officer must review and dispatch this report.'}]}
    revision = {'verdict':'REVISION_REQUESTED','confidence':0,'matched_items':[],
        'mismatch_reason':'Local offline mode cannot verify field work. Request human verification.'}
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            enrichment.process_local_submissions()
            routing.process_batch()
            planner.run_once(fixture=handoff)
            judge.run_once(fixture=revision)
            from nivaran_db.conn import connect
            from services.tools.escalation import scan
            from services.tools.escalation_notifications import dispatch
            with connect() as db:
                scan(db)
                dispatch(db)
                from services.tools import reminders
                reminders.scan(db)
                reminders.dispatch(db)
        except Exception:
            logging.exception('Local worker cycle failed; database work remains retryable')
        time.sleep(2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database-url')
    parser.add_argument('--stop',action='store_true')
    parser.add_argument('--restart',action='store_true')
    parser.add_argument('--worker',action='store_true',help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        worker()
        return
    STATE.mkdir(parents=True,exist_ok=True)
    processes = STATE/'processes.json'
    if processes.exists():
        if not (args.stop or args.restart):
            raise SystemExit('Local process state exists. Use --restart or --stop.')
        for pid in json.loads(processes.read_text()).values():
            try:
                os.killpg(pid,signal.SIGTERM)
            except ProcessLookupError:
                pass
        processes.unlink()
    if args.stop:
        return
    saved = STATE/'environment.json'
    previous = json.loads(saved.read_text()) if saved.exists() else {}
    dsn = args.database_url or previous.get('DATABASE_URL') or os.getenv('DATABASE_URL','')
    target = urlsplit(dsn)
    if target.scheme not in {'postgres','postgresql'} or target.hostname not in {'localhost','127.0.0.1','::1'}:
        raise SystemExit('A migrated, seeded loopback PostgreSQL database is required.')
    # Build an explicit environment: never inherit production credentials/settings.
    env = {key:os.environ[key] for key in ('PATH','HOME','TMPDIR','LANG') if key in os.environ}
    # Local synthetic/browser verification shares one loopback client IP.
    env.update(RATE_LIMIT_PER_MIN='1000000',DATABASE_URL=dsn,NIVARAN_DB_PERSIST='1',NIVARAN_ALLOW_INMEMORY='0',
        NIVARAN_WORKFLOW_REVIEW='1',NIVARAN_DURABLE_INTAKE='1',NIVARAN_ESCALATION='1',NIVARAN_POLICY_RUNTIME='1',NIVARAN_POLICY_UPDATES='1',NIVARAN_USE_AGENT='1',LLM_PROVIDER='mock',
        EMBEDDING_PROVIDER='mock',NIVARAN_INCIDENT_DESKS='1',NIVARAN_AGENT_WORKFLOW='1',
        NIVARAN_LOCAL_SUBMISSION_OUTBOX='1',WORKER_SQS_ENABLED='0',CITIZEN_EMAIL_ENABLED='0',
        LANGFUSE_ENABLED='0',NIVARAN_GEOCODER='off',STORAGE_BACKEND='local',
        LOCAL_UPLOAD_DIR=str(STATE/'uploads'),NIVARAN_LOCAL_API='http://127.0.0.1:8008',
        VITE_API_BASE='http://127.0.0.1:8008',VITE_INCIDENT_DESKS='true',
        OFFICER_JWT_SECRET=previous.get('OFFICER_JWT_SECRET') or secrets.token_hex(32),
        CITIZEN_JWT_SECRET=previous.get('CITIZEN_JWT_SECRET') or secrets.token_hex(32),
        PYTHONPATH=os.pathsep.join(str(ROOT/path) for path in
            ('services/api','packages/catalog','packages/contracts','packages/db','packages/resolution','.')))
    saved.write_text(json.dumps(env));saved.chmod(0o600)
    python = str(ROOT/'.venv/bin/python')
    commands = [('api',[python,'-m','uvicorn','main:app','--host','127.0.0.1','--port','8008'],ROOT/'services/api'),
        ('web',['npm','run','dev'],ROOT/'apps/web'),
        ('admin',['npm','run','dev','--','--host','127.0.0.1'],ROOT/'apps/admin'),
        ('workers',[python,str(Path(__file__).resolve()),'--worker'],ROOT)]
    pids = {}
    for name,command,cwd in commands:
        with (STATE/f'{name}.log').open('a') as log:
            child = subprocess.Popen(command,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        pids[name] = child.pid
    processes.write_text(json.dumps(pids))
    for url in ('http://127.0.0.1:8008/health','http://127.0.0.1:5175','http://127.0.0.1:5174'):
        deadline = time.monotonic()+15
        while True:
            try:
                with urlopen(url,timeout=1) as response:
                    if response.status == 200:
                        break
            except Exception:
                pass
            if time.monotonic() >= deadline:
                raise SystemExit(f'Local service did not become ready: {url}. Check .local/phase4 logs.')
            time.sleep(.2)
    print('Citizen: http://127.0.0.1:5175 | Officer: http://127.0.0.1:5174 | API: http://127.0.0.1:8008/docs')
    print('Offline providers enabled. Logs: .local/phase4/*.log. Stop with --stop.')


if __name__ == '__main__':
    main()
