# resolution-worker

Runs the post-classification **resolution layer** on routed grievances: turns a
*classified* grievance into a *solved* one. AI never does field work — it files a
department work/inspection/referral **task**, records the action, drives citizen
confirmation, and closes (AI only for non-locked categories after confirmation;
the five locked sensitive categories are human-close only).

## Layout
- Core logic (pure, offline-testable) lives in `packages/resolution/` —
  playbook (data), department-task model, `Notifier`/`AuditNotifier`,
  `ResolutionStore`, and the deterministic `ResolutionSolver` loop.
- `pg_store.py` — `PgResolutionStore`: psycopg-backed `ResolutionStore`.
- `worker.py` — entry points:
  - `resolve_grievance(gid)` — run `solve()` for one grievance (idempotent).
  - `complete_department_task(task_id, actor)` — officer marked a task done →
    citizen-confirmation step.
  - `apply_citizen_feedback(gid, feedback)` — SATISFIED → AI close; NOT_SATISFIED
    → dispute/reopen to human.
  - `sweep_sla()` — escalate past-SLA grievances to the human queue.
  - `main()` — batch-scan unresolved routed grievances and solve them.

## Notifications
Channel is **deferred**. `AuditNotifier` writes a PII-free `outbox_events`
(`CITIZEN_NOTIFY`) row only; a real channel (email/bot) plugs in behind the same
`Notifier` interface with no solver change. See
`docs/CITIZEN_NOTIFICATION_AND_ACCESS.md`.

## Migrations
`packages/seed-data/sql/84-department_tasks.sql`,
`85-grievance-resolution-fields.sql`, `86-resolution_playbook.sql`. Additive and
idempotent, but **not** auto-applied to live RDS — apply via the coordinated
`packages/db/migrate.py` deploy.

## Config
`DATABASE_URL` (required), `PGBOUNCER`, `RESOLUTION_BATCH_LIMIT`. Tests are
offline (`packages/resolution/tests/`) using the in-memory store.
