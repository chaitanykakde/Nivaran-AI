"""Scoped ownership timeline and durable in-app notification inbox."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from domain.incident_desk import central
from guards.officer_auth import OfficerPrincipal, require_officer
from routers.officer import _connect
from services.tools import escalation

router = APIRouter(prefix='/api/officer/escalations', tags=['escalation'])
P = Annotated[OfficerPrincipal, Depends(require_officer)]


def access(p):
    if not escalation.enabled():
        raise HTTPException(404,'Escalation is disabled')
    if p.role not in {'OFFICER','RESOLVING_OFFICER','SUPER_ADMIN','SUPER_ADMIN_READONLY'}:
        raise HTTPException(403,'Officer access required')


def scope(db, gid, p):
    row = db.execute('SELECT * FROM grievances WHERE grievance_id=%s',(gid,)).fetchone()
    if not row:
        raise HTTPException(404,'Report is unavailable')
    protected = db.execute(
                     'SELECT sensitive OR identity_hiding AS protected FROM category_master WHERE category_id=%s',
                     (row['category_id'],)).fetchone()['protected']
    if (row['sensitive'] or row['identity_hiding'] or protected) and not p.can_review_protected_cases:
        raise HTTPException(403,'Protected report access required')
    if p.role == 'OFFICER':
        in_dept = row['responsible_department_id'] == p.department_id
        if not in_dept and row.get('incident_id'):
            in_dept = bool(db.execute(
                """SELECT 1 FROM incident_work_orders
                   WHERE incident_id=%s AND department_id=%s AND status<>'RETURNED' LIMIT 1""",
                (row['incident_id'], p.department_id),
            ).fetchone())
        if not in_dept or (p.taluka_scope and row['taluka_id'] != p.taluka_scope):
            raise HTTPException(403,'Outside department or taluka scope')
    return row


@router.get('/owners')
def owners(p: P):
    access(p)
    central(p)
    with _connect(readonly=True) as db:
        return {'owners':db.execute('SELECT * FROM escalation_owners ORDER BY department_id,level').fetchall()}


@router.get('/notifications')
def notifications(p: P, limit: int = Query(50,ge=1,le=100), offset: int = Query(0, ge=0)):
    access(p)
    with _connect(readonly=True) as db:
        rows = db.execute("""SELECT n.*,g.taluka_id,count(*) OVER () AS total FROM escalation_notifications n
                      JOIN grievances g USING(grievance_id) JOIN category_master c ON c.category_id=g.category_id
                      WHERE n.audience='OFFICER' AND (NOT(g.sensitive OR g.identity_hiding OR c.sensitive OR c.identity_hiding) OR %s)
                      AND (%s OR (n.level=%s AND n.kind<>'INTERVENTION_REQUIRED' AND n.department_id=%s AND g.responsible_department_id=%s
                           AND (%s::text IS NULL OR g.taluka_id=%s)))
                      ORDER BY n.delivered_at DESC,n.notification_id LIMIT %s OFFSET %s""",
                      (p.can_review_protected_cases,p.role != 'OFFICER',p.department_level,p.department_id,p.department_id,p.taluka_scope,p.taluka_scope,limit,offset)).fetchall()
    total = rows[0]["total"] if rows else offset
    for row in rows:
        row.pop("total")
    return {"notifications": rows, "total": total}


@router.get('/delivery-status')
def delivery_status(p: P, pending_only: bool = False):
    access(p)
    central(p)
    with _connect(readonly=True) as db:
        return {'deliveries':db.execute("""SELECT o.event_id,o.status,o.retry_count,o.next_attempt_at,o.sent_at,
                           x.grievance_id,x.kind,x.to_level FROM outbox_events o
                           JOIN escalation_events x ON x.event_id::text=o.payload->>'event_id'
                           JOIN grievances g ON g.grievance_id=x.grievance_id JOIN category_master c ON c.category_id=g.category_id
                           WHERE o.event_type='ESCALATION_NOTIFY' AND (NOT %s OR o.status<>'SENT')
                             AND (NOT(g.sensitive OR g.identity_hiding OR c.sensitive OR c.identity_hiding) OR %s)
                           ORDER BY o.created_at DESC LIMIT 100""",(pending_only,p.can_review_protected_cases,)).fetchall()}


@router.get('/sla-notifications')
def sla_notifications(p: P, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    access(p)
    with _connect(readonly=True) as db:
        rows = db.execute(
            """SELECT n.event_id,n.work_order_id,n.tier,n.due_at,n.recorded_at,
                      i.incident_code,n.department_id,n.audience_key,count(*) OVER () AS total
               FROM sla_notifications n JOIN incident_work_orders w ON w.id=n.work_order_id
               JOIN incidents i ON i.incident_id=n.incident_id
               WHERE n.disposition='DELIVERED' AND n.due_at=w.due_at
                 AND w.work_round=i.work_round AND w.status IN
                     ('ASSIGNED','IN_PROGRESS','PARTIALLY_RESOLVED','REVISION_REQUESTED')
                 AND i.status NOT IN ('RESOLVED_PENDING_ACK','RESOLVED','CLOSED')
                 AND (%s OR (n.audience_key=%s AND w.department_id=%s
                      AND (%s::text IS NULL OR w.taluka_id=%s)))
                 AND (%s OR (NOT i.is_private_isolated AND NOT EXISTS
                     (SELECT 1 FROM grievances g JOIN category_master c USING(category_id)
                      WHERE g.incident_id=i.incident_id AND
                      (g.sensitive OR g.identity_hiding OR c.sensitive OR c.identity_hiding))))
               ORDER BY n.recorded_at DESC,n.event_id LIMIT %s OFFSET %s""",
            (p.role != 'OFFICER',p.department_id,p.department_id,p.taluka_scope,
             p.taluka_scope,p.can_review_protected_cases,limit,offset),
        ).fetchall()
    total = rows[0]["total"] if rows else offset
    for row in rows:
        row.pop("total")
    return {"reminders": rows, "total": total}


@router.get('/sla-delivery-status')
def sla_delivery_status(p: P, pending_only: bool = False):
    access(p)
    central(p)
    with _connect(readonly=True) as db:
        return {'deliveries':db.execute(
            """SELECT o.event_id,o.status,o.retry_count,n.disposition,i.incident_code
               FROM outbox_events o LEFT JOIN sla_notifications n USING(event_id)
               JOIN incident_work_orders w ON w.id::text=o.payload->>'work_order_id'
               JOIN incidents i ON i.incident_id=w.incident_id
               WHERE o.event_type IN ('SLA_DEPT_REMINDER','SLA_CENTRAL_ESCALATION')
                 AND (NOT %s OR o.status<>'SENT')
                 AND (%s OR (NOT i.is_private_isolated AND NOT EXISTS
                     (SELECT 1 FROM grievances g JOIN category_master c USING(category_id)
                      WHERE g.incident_id=i.incident_id AND
                      (g.sensitive OR g.identity_hiding OR c.sensitive OR c.identity_hiding))))
               ORDER BY (o.status<>'SENT') DESC,o.created_at DESC LIMIT 100""",
            (pending_only,p.can_review_protected_cases,),
        ).fetchall()}


@router.get('/{grievance_id}')
def timeline(grievance_id: str, p: P):
    access(p)
    with _connect() as db:
        row = scope(db,grievance_id,p)
        result = escalation.snapshot(db,grievance_id)
        if not result:
            escalation.sync_case(db,row)
            result = escalation.snapshot(db,grievance_id)
        if not result:
            raise HTTPException(404,'Ownership is not initialized for this report')
        return result


from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field
from security import scrub_text


class ForwardRequest(BaseModel):
    request_id: UUID
    from_level: Literal['DUTY','SUPERVISOR','SENIOR']
    reason: str = Field(min_length=10,max_length=1000)


@router.post('/{grievance_id}/forward')
def forward(grievance_id: str, req: ForwardRequest, p: P):
    access(p)
    if p.role!='OFFICER':
        raise HTTPException(403,'Only the responsible department officer can forward this complaint')
    with _connect() as db:
        # Match the normal policy -> incident -> grievance lock ordering.
        from nivaran_catalog.live_policy import current
        current(db,lock=True)
        row=scope(db,grievance_id,p)
        if row.get('incident_id'):
            db.execute('SELECT incident_id FROM incidents WHERE incident_id=%s FOR UPDATE',(row['incident_id'],)).fetchone()
        row=db.execute('SELECT * FROM grievances WHERE grievance_id=%s FOR UPDATE',(grievance_id,)).fetchone()
        scope(db,grievance_id,p)
        key=f'officer-forward:{p.user_id}:{req.request_id}'
        if db.execute('SELECT 1 FROM escalation_events WHERE grievance_id=%s AND trigger_key=%s',(grievance_id,key)).fetchone():
            return {'forwarded':True,'already_processed':True}
        state=escalation.sync_case(db,row)
        if (not state or state['intervention_required'] or row['status'] in escalation.PAUSED
            or state['level']!=req.from_level or state['level']!=p.department_level):
            raise HTTPException(409,'Only the current responsible level can forward an active complaint')
        escalation.advance(db,row,key,'OFFICER_REQUEST')
        db.execute("""INSERT INTO audit_logs(actor,actor_type,actor_id,action,grievance_id,reason_code,metadata)
                      VALUES (%s,'HUMAN_OFFICER',%s,'escalation.officer_forward',%s,'OFFICER_REQUEST',
                      jsonb_build_object('reason',%s::text))""",
                   (p.username,p.user_id,grievance_id,scrub_text(req.reason)))
        return {'forwarded':True,'already_processed':False}
