"""Contact snapshots are only projected through scoped officer case details."""
from __future__ import annotations

from guards.officer_auth import OfficerPrincipal


def order_contacts(db, order_id, principal: OfficerPrincipal) -> list[dict]:
    return db.execute(
        """SELECT f.grievance_id, contact.full_name, contact.mobile_number,
                  CASE WHEN privacy.withheld THEN 'WITHHELD'
                       WHEN contact.grievance_id IS NULL THEN 'UNAVAILABLE'
                       ELSE 'AVAILABLE' END AS state
           FROM incident_work_orders w JOIN incidents i USING (incident_id)
           JOIN grievance_contact_flags f ON f.incident_id=i.incident_id
           CROSS JOIN LATERAL (
               SELECT w.is_redacted OR i.is_private_isolated OR f.withheld OR EXISTS (
                   SELECT 1 FROM grievance_contact_flags other
                   WHERE other.incident_id=i.incident_id AND other.protected
               ) AS withheld
           ) privacy
           LEFT JOIN grievance_citizen_contacts contact
             ON contact.grievance_id=f.grievance_id AND NOT privacy.withheld
           WHERE w.id=%s AND w.department_id=%s
             AND (%s::text IS NULL OR w.taluka_id=%s)
             AND w.work_round=i.work_round AND w.status<>'RETURNED' AND w.superseded_by IS NULL
           ORDER BY f.grievance_id""",
        (order_id, principal.department_id, principal.taluka_scope, principal.taluka_scope),
    ).fetchall()


def legacy_contact(db, grievance_id, principal: OfficerPrincipal) -> dict | None:
    return db.execute(
        """SELECT contact.full_name, contact.mobile_number,
                  CASE WHEN privacy.withheld THEN 'WITHHELD'
                       WHEN contact.grievance_id IS NULL THEN 'UNAVAILABLE'
                       ELSE 'AVAILABLE' END AS state
           FROM grievance_contact_flags f JOIN grievances g USING (grievance_id)
           LEFT JOIN incidents i ON i.incident_id=g.incident_id
           CROSS JOIN LATERAL (
               SELECT f.withheld OR COALESCE(i.is_private_isolated,false) OR EXISTS (
                   SELECT 1 FROM grievance_contact_flags other
                   WHERE other.incident_id=f.incident_id AND other.protected
               ) AS withheld
           ) privacy
           LEFT JOIN grievance_citizen_contacts contact
             ON contact.grievance_id=f.grievance_id AND NOT privacy.withheld
           WHERE g.grievance_id=%s AND g.responsible_department_id=%s
             AND (%s::text IS NULL OR g.taluka_id=%s)
             AND (g.ext_metadata->>'department_assignment_pending') IS DISTINCT FROM 'true'
             AND (g.assigned_officer IS NULL OR g.assigned_officer IN (%s,%s))""",
        (grievance_id, principal.department_id, principal.taluka_scope, principal.taluka_scope,
         principal.username, principal.user_id),
    ).fetchone()
