-- Durable internal delivery receipts, separate from external email delivery.
CREATE TABLE IF NOT EXISTS sla_notifications (
    event_id uuid PRIMARY KEY REFERENCES outbox_events(event_id),
    incident_id uuid NOT NULL REFERENCES incidents(incident_id),
    work_order_id uuid NOT NULL REFERENCES incident_work_orders(id),
    department_id text NOT NULL REFERENCES department_directory(department_id),
    audience_key text NOT NULL,
    tier text NOT NULL CHECK (tier IN ('WATCH','HIGH_RISK','CRITICAL','BREACHED')),
    due_at timestamptz NOT NULL,
    disposition text NOT NULL CHECK (disposition IN ('DELIVERED','SUPERSEDED')),
    recorded_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_sla_notifications_inbox
    ON sla_notifications(audience_key,recorded_at DESC);
