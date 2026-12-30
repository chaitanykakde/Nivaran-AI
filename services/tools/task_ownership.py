"""Move one task without returning independent work; stop unchanged owner loops."""
import os
from uuid import uuid4
from fastapi import HTTPException
from psycopg.types.json import Jsonb

from security import scrub_text
from services.tools.outbox import publish


def enabled():
    return os.getenv('NIVARAN_WORKFLOW_REVIEW','0')=='1'


def move(db,incident,order,target,reason):
    order=db.execute('SELECT * FROM incident_work_orders WHERE id=%s FOR UPDATE',(order['id'],)).fetchone()
    if order['superseded_by']:
        replacement=db.execute('SELECT * FROM incident_work_orders WHERE id=%s',(order['superseded_by'],)).fetchone()
        if replacement['department_id']==target:
            return {'order':replacement,'blocked':False,'already_moved':True}
        raise HTTPException(409,'This task has already moved. Refresh the case.')
    if order['transfer_blocked']:
        raise HTTPException(409,'A senior officer must review this task before any further transfer.')
    if order['work_round']!=incident['work_round'] or order['status'] in {'VERIFIED_PASS','WORK_COMPLETED','WAIVED','PENDING_VERIFICATION'}:
        raise HTTPException(409,'Only current unfinished work can be reassigned.')
    if target=='D020' or not db.execute('SELECT 1 FROM department_directory WHERE department_id=%s',(target,)).fetchone():
        raise HTTPException(422,'Choose an executing department.')
    history=db.execute('SELECT * FROM task_owner_events WHERE task_key=%s ORDER BY occurred_at,event_id',(order['task_key'],)).fetchall()
    if not history:
        db.execute("""INSERT INTO task_owner_events(task_key,work_order_id,to_department,progress_revision,reason)
                      VALUES (%s,%s,%s,%s,'Initial task owner')""",(order['task_key'],order['id'],order['department_id'],order['progress_revision']))
    loop=target==order['department_id'] or any(event['to_department']==target and event['progress_revision']==order['progress_revision'] for event in history)
    if loop:
        db.execute('UPDATE incident_work_orders SET transfer_blocked=true WHERE id=%s',(order['id'],))
        db.execute("UPDATE incidents SET routing_lane='HUMAN_QUEUE',updated_at=now() WHERE incident_id=%s",(incident['incident_id'],))
        from services.tools import escalation
        if escalation.enabled():
            for row in db.execute('SELECT * FROM grievances WHERE incident_id=%s AND NOT is_historical ORDER BY grievance_id FOR UPDATE',(incident['incident_id'],)).fetchall():
                state=escalation.sync_case(db,row)
                while state and state['level']!='SENIOR':
                    escalation.advance(db,row,f"task-loop:{order['id']}:{state['level']}",'TASK_TRANSFER_LOOP')
                    state=db.execute('SELECT * FROM case_escalations WHERE grievance_id=%s',(row['grievance_id'],)).fetchone()
        return {'blocked':True,'message':'This task has returned to an earlier team without recorded progress. A senior officer will review it.'}
    if db.execute('SELECT 1 FROM incident_work_orders WHERE incident_id=%s AND work_round=%s AND department_id=%s AND superseded_by IS NULL',
                  (incident['incident_id'],incident['work_round'],target)).fetchone():
        raise HTTPException(409,'That department already has work in this round. Review the tasks together before transferring.')
    new_id=uuid4()
    new=db.execute("""INSERT INTO incident_work_orders(id,incident_id,joint_work_order_id,work_round,department_id,taluka_id,
                    instructions,is_redacted,proof_required,due_at,task_key,progress_revision)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                   (new_id,incident['incident_id'],order['joint_work_order_id'],order['work_round'],target,order['taluka_id'],
                    order['instructions'],order['is_redacted'],order['proof_required'],order['due_at'],order['task_key'],order['progress_revision'])).fetchone()
    db.execute("UPDATE incident_work_orders SET status='RETURNED',superseded_by=%s,updated_at=now() WHERE id=%s",(new_id,order['id']))
    db.execute('UPDATE work_order_dependencies SET predecessor_id=%s WHERE predecessor_id=%s',(new_id,order['id']))
    db.execute('UPDATE work_order_dependencies SET successor_id=%s WHERE successor_id=%s',(new_id,order['id']))
    db.execute("""INSERT INTO task_owner_events(task_key,work_order_id,from_department,to_department,progress_revision,reason)
                  VALUES (%s,%s,%s,%s,%s,%s)""",(order['task_key'],new_id,order['department_id'],target,order['progress_revision'],scrub_text(reason)))
    memory=db.execute('SELECT * FROM incident_agent_memory WHERE incident_id=%s AND work_round=%s ORDER BY brief_version DESC LIMIT 1',
                      (incident['incident_id'],incident['work_round'])).fetchone()
    if memory and memory['verification_brief']:
        brief=dict(memory['verification_brief']);checks=dict(brief['department_checklists'])
        checks[target]=checks.pop(order['department_id'],[{'id':'assigned-work','requirement':order['instructions'],'evidence_kind':'DOCUMENTED'}])
        brief['department_checklists']=checks
        db.execute("""INSERT INTO incident_agent_memory(incident_id,work_round,brief_version,verification_brief)
                      VALUES (%s,%s,%s,%s)""",(incident['incident_id'],incident['work_round'],memory['brief_version']+1,Jsonb(brief)))
    version=db.execute("""UPDATE incidents SET workflow_version=workflow_version+1,status='WAITING_ON_DEPT',
                          routing_lane='HUMAN_QUEUE',updated_at=now() WHERE incident_id=%s RETURNING workflow_version""",(incident['incident_id'],)).fetchone()['workflow_version']
    from nivaran_contracts.messaging import WorkOrderSubmitted
    for pending in db.execute("SELECT * FROM incident_work_orders WHERE incident_id=%s AND work_round=%s AND status='PENDING_VERIFICATION'",(incident['incident_id'],incident['work_round'])).fetchall():
        event=WorkOrderSubmitted(incident_id=incident['incident_id'],work_round=incident['work_round'],workflow_version=version,work_order_id=pending['id'],submission_version=pending['submission_version'])
        publish(db,'WORK_ORDER_SUBMITTED',f"judge-transfer:{pending['id']}:{pending['submission_version']}:{version}",incident['incident_id'],event.model_dump(mode='json'))
    return {'order':new,'blocked':False,'already_moved':False}
