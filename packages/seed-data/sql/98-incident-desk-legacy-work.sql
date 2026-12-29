-- The current-slot conflict target also supports replay after task reassignment.
ALTER TABLE incident_work_orders ADD COLUMN IF NOT EXISTS superseded_by uuid REFERENCES incident_work_orders(id);
-- Carry active legacy department work into the current incident round.
-- Existing task history remains available for audit and rollback.
CREATE TEMP TABLE incident_desk_legacy_orders ON COMMIT DROP AS
WITH pending_incidents AS (
    SELECT DISTINCT i.incident_id
    FROM department_tasks t
    JOIN grievances g USING (grievance_id)
    JOIN incidents i USING (incident_id)
    WHERE t.status <> 'done'
      AND NOT g.is_historical
      AND g.status NOT IN ('RESOLVED','RESOLVED_PENDING_ACK','CLOSED','DISPUTED','REOPENED')
      AND i.status IN ('OPEN','IN_REVIEW','PARTIALLY_RESOLVED','WAITING_ON_DEPT')
      AND NOT EXISTS (
          SELECT 1 FROM incident_work_orders w WHERE w.incident_id=i.incident_id
      )
)
SELECT i.incident_id, i.work_round, t.department_id, NULLIF(i.taluka_id,'UNMAPPED') AS taluka_id,
       CASE WHEN bool_and(t.status='done') THEN 'WORK_COMPLETED'
            WHEN bool_or(t.status IN ('in_progress','blocked')) THEN 'IN_PROGRESS'
            ELSE 'ASSIGNED' END AS status,
       COALESCE(min(t.due_at),i.sla_deadline,now()+interval '1 day') AS due_at,
       i.is_private_isolated OR EXISTS (
           SELECT 1 FROM grievances m WHERE m.incident_id=i.incident_id AND (m.sensitive OR m.identity_hiding)
       ) AS is_redacted,
       min(t.created_at) AS created_at,
       max(t.updated_at) AS updated_at
FROM pending_incidents p
JOIN incidents i USING (incident_id)
JOIN grievances g USING (incident_id)
JOIN department_tasks t USING (grievance_id)
WHERE NOT g.is_historical
  AND g.status NOT IN ('RESOLVED','RESOLVED_PENDING_ACK','CLOSED','DISPUTED','REOPENED')
GROUP BY i.incident_id,t.department_id;

INSERT INTO joint_work_orders(incident_id,created_by)
SELECT incident_id,'legacy-work-migration'
FROM incident_desk_legacy_orders
GROUP BY incident_id HAVING count(*)>1
ON CONFLICT (incident_id) DO NOTHING;

INSERT INTO incident_work_orders(
    incident_id,joint_work_order_id,work_round,department_id,taluka_id,status,instructions,
    due_at,is_redacted,created_at,updated_at,completed_at
)
SELECT o.incident_id,j.id,o.work_round,o.department_id,o.taluka_id,o.status,
       'Continued from the previous department task. Review the incident and verify field work.',
       o.due_at,o.is_redacted,o.created_at,o.updated_at,
       CASE WHEN o.status='WORK_COMPLETED' THEN o.updated_at END
FROM incident_desk_legacy_orders o
LEFT JOIN joint_work_orders j USING (incident_id)
ON CONFLICT (incident_id,work_round,department_id) WHERE superseded_by IS NULL DO NOTHING;

UPDATE incidents i
SET routing_lane='HUMAN_QUEUE',status='WAITING_ON_DEPT',provisional=false,
    joint_work_order=EXISTS (SELECT 1 FROM joint_work_orders j WHERE j.incident_id=i.incident_id),
    department_id=CASE WHEN EXISTS (SELECT 1 FROM joint_work_orders j WHERE j.incident_id=i.incident_id)
                       THEN 'D020' ELSE i.department_id END,
    updated_at=now()
WHERE i.incident_id IN (SELECT incident_id FROM incident_desk_legacy_orders);

UPDATE grievances g
SET routing_lane='HUMAN_QUEUE',human_review=true,updated_at=now()
WHERE g.incident_id IN (SELECT incident_id FROM incident_desk_legacy_orders)
  AND NOT g.is_historical
  AND g.status NOT IN ('RESOLVED','RESOLVED_PENDING_ACK','CLOSED');
