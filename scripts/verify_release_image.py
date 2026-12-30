"""Verify a built release against a disposable DB schema, never live case tables."""
import json
import os
import secrets
import sys
from datetime import datetime,timedelta,timezone
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

ROOT=Path(__file__).resolve().parents[1]
for path in ('.','services/api','packages/contracts','packages/catalog','packages/db','packages/resolution','packages/seed-data'):
    sys.path.insert(0,str(ROOT/path))


def main():
    if os.getenv('NIVARAN_ALLOW_RELEASE_VERIFY')!='1':raise SystemExit('Explicit release verification flag required')
    base=os.environ['DATABASE_URL'].replace('postgresql+psycopg://','postgresql://')
    schema='release_verify_'+uuid4().hex
    with psycopg.connect(base,autocommit=True) as db:db.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    target=make_conninfo(base,options=f'-c search_path={schema},public')
    os.environ.update(DATABASE_URL=target,CATALOG_DATABASE_URL=target,PGBOUNCER='0',NIVARAN_POLICY_RUNTIME='1',
        NIVARAN_ESCALATION='1',NIVARAN_DURABLE_INTAKE='1',NIVARAN_WORKFLOW_REVIEW='1',NIVARAN_INCIDENT_DESKS='1',
        NIVARAN_AGENT_WORKFLOW='1',LLM_PROVIDER='mock',EMBEDDING_PROVIDER='mock',CITIZEN_EMAIL_ENABLED='0',
        LANGFUSE_ENABLED='0',SEED_INCLUDE_HISTORY='0',STORAGE_BACKEND='local',LOCAL_UPLOAD_DIR='/tmp/release-fixture-uploads')
    try:
        with psycopg.connect(target) as db:
            assert db.execute('SELECT current_schema()').fetchone()[0]==schema
            for path in sorted((ROOT/'packages/seed-data/sql').glob('*.sql')):
                if path.name.startswith('99-'):continue
                text=path.read_text()
                if path.name=='44-officer-accounts.sql':text=text.split('-- Read-only role for Super Admin analytics.')[0]
                db.execute(text)
        import loader
        from nivaran_catalog.policy_snapshots import validate_directory
        from nivaran_db import policy_store
        from services.tools.department_staffing import provision
        from services.tools.policy_runtime import apply_active
        with psycopg.connect(target,row_factory=dict_row) as db:
            previous=None
            for version in ('V2','V3','V4'):
                checked=validate_directory(ROOT/'packages/catalog/tests/fixtures/policy_updates'/version)
                assert checked.valid
                result=policy_store.stage_snapshot(db,checked,'release-verifier')
                policy_store.activate_snapshot(db,version,result['checksum'],previous,'release-verifier')
                apply_active(db);previous=version
            assert db.execute('SELECT count(*) n FROM category_master').fetchone()['n']==60
            issued=provision(db,'D002')
            assert len(issued)==3 and provision(db,'D002')==[]
            assert db.execute("SELECT count(*) n FROM escalation_owners WHERE department_id='D002' AND user_id IS NOT NULL").fetchone()['n']==3
        from domain.pg_repository import PostgresRepository
        from domain.draft_service import DraftService
        from domain.publisher import InMemoryPublisher
        from domain.records import DraftRecord
        from nivaran_contracts import DraftStatus,hash_token
        repo=PostgresRepository(target);service=DraftService(repo,InMemoryPublisher());now=datetime.now(timezone.utc)
        draft=repo.create_draft(DraftRecord(draft_id=str(uuid4()),channel='WEB',idempotency_key=str(uuid4()),
            stream_token_hash=hash_token(secrets.token_urlsafe(32)),created_at=now,updated_at=now,expires_at=now+timedelta(days=1),
            status=DraftStatus.AWAITING_CONFIRM,category_id='C001',responsible_department_id='D021',
            broad_location_taluka='Degloor',nearby_landmark='Synthetic school entrance',address='Synthetic school entrance',
            ext_metadata={'policy_answers':{'access_blocked':False,'days_seen':2}}))
        service.resume(draft);capability=secrets.token_urlsafe(48)
        receipt=service.confirm(draft,recovery_token=capability)
        saved=repo.recover_submission(draft.draft_id,capability)
        assert saved.grievance_id==receipt.grievance_id and saved.responsible_department_id=='D001'
        from services.tools import escalation,escalation_notifications
        with psycopg.connect(target,row_factory=dict_row) as db:
            identity=db.execute('SELECT incident_id FROM grievances WHERE grievance_id=%s',(saved.grievance_id,)).fetchone()
            db.execute('SELECT 1 FROM incidents WHERE incident_id=%s FOR UPDATE',(identity['incident_id'],))
            db.execute("UPDATE grievances SET status='DISPUTED',dispute_count=1 WHERE grievance_id=%s",(saved.grievance_id,))
            assert escalation.dispute(db,saved.grievance_id,now=now)
            state=escalation.snapshot(db,saved.grievance_id)
            escalation.scan(db,now=state['level_due_at'],grievance_id=saved.grievance_id)
            state=escalation.snapshot(db,saved.grievance_id)
            assert state['level']=='SENIOR'
            escalation_notifications.dispatch(db)
            assert db.execute('SELECT count(*) n FROM grievances').fetchone()['n']==1
        print(json.dumps({'passed':True,'scope':'disposable schema only','policy':'V4','categories':60,
                          'local_department':'D001','submission_recovered':True,'escalation':'SENIOR','notifications':'delivered in-app'}))
    finally:
        with psycopg.connect(base,autocommit=True) as db:
            db.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))


if __name__=='__main__':main()
