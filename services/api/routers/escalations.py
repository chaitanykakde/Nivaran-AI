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
    if (row['sensitive'] or row['identity_hiding'] or protected) and not p.can_view_sensitive:
        raise HTTPException(403,'Protected report access required')
    if p.role == 'OFFICER' and (row['responsible_department_id'] != p.department_id or
        (p.taluka_scope and row['taluka_id'] != p.taluka_scope)):
        raise HTTPException(403,'Outside department or taluka scope')
    return row


@router.get('/owners')
def owners(p: P):
    access(p)
    central(p)
    with _connect(readonly=True) as db:
        return {'owners':db.execute('SELECT * FROM escalation_owners ORDER BY department_id,level').fetchall()}


@router.get('/notifications')
def notifications(p: P, limit: int = Query(50,ge=1,le=100)):
    access(p)
    with _connect(readonly=True) as db:
        rows = db.execute("""SELECT n.*,g.taluka_id FROM escalation_notifications n
                      JOIN grievances g USING(grievance_id) JOIN category_master c ON c.category_id=g.category_id
                      WHERE n.audience='OFFICER' AND (NOT(g.sensitive OR g.identity_hiding OR c.sensitive OR c.identity_hiding) OR %s)
                      AND (%s OR (n.department_id=%s AND g.responsible_department_id=%s
                           AND (%s::text IS NULL OR g.taluka_id=%s)))
                      ORDER BY n.delivered_at DESC,n.notification_id LIMIT %s""",
                      (p.can_view_sensitive,p.role != 'OFFICER',p.department_id,p.department_id,p.taluka_scope,p.taluka_scope,limit)).fetchall()
        return {'notifications':rows}


@router.get('/delivery-status')
def delivery_status(p: P):
    access(p)
    central(p)
    with _connect(readonly=True) as db:
        return {'deliveries':db.execute("""SELECT o.event_id,o.status,o.retry_count,o.next_attempt_at,o.sent_at,
                           x.grievance_id,x.kind,x.to_level FROM outbox_events o
                           JOIN escalation_events x ON x.event_id::text=o.payload->>'event_id'
                           JOIN grievances g ON g.grievance_id=x.grievance_id JOIN category_master c ON c.category_id=g.category_id
                           WHERE o.event_type='ESCALATION_NOTIFY'
                             AND (NOT(g.sensitive OR g.identity_hiding OR c.sensitive OR c.identity_hiding) OR %s)
                           ORDER BY o.created_at DESC LIMIT 100""",(p.can_view_sensitive,)).fetchall()}


@router.get('/{grievance_id}')
def timeline(grievance_id: str, p: P):
    access(p)
    with _connect(readonly=True) as db:
        scope(db,grievance_id,p)
        result = escalation.snapshot(db,grievance_id)
        if not result:
            raise HTTPException(404,'Ownership is not initialized for this report')
        return result
