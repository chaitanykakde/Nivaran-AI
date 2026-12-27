# Existing system analysis

Baseline: phase-2-test f4241d5. Analysis completed before MCP implementation.

## Frontends
Citizen web and Android share Flutter apps/mobile: screens/intake_shell.dart, citizen_account_page.dart and track_page.dart. state/intake_controller.dart owns conversation, draft, receipt and account state. The old React apps/web was removed upstream. React apps/admin provides case lists, detail, assignment, audit and resolution. Flutter officer and superadmin portals also exist. Citizen intake supports taluka/landmark text, GPS and multipart photos with metadata stripping; it has no ward picker backed by a ward directory.

## API and workflow
Python FastAPI services/api/main.py mounts intake, agent analysis, reference, citizen auth, attachments, grievance status, speech and officer/admin routes. API_INVENTORY.md maps every source endpoint; openapi.backend.json contains request/response types. Registration is start (deduplicated by channel/message_id), reply/edit, optional GPS/photo upload, review, explicit confirm. Backend determines category, department, privacy, completeness and routing. Start returns a one-time stream capability; confirm returns an actual GRV and receipt capability. MCP must reuse this lifecycle, not invent a create endpoint. Category/department IDs must come from live reference APIs. No ward/district hierarchy API exists.

## Database
PostgreSQL 16 / pgvector. SQL definitions and incremental migrations: packages/seed-data/sql. Tables: category_master, department_directory, talukas, grievance_history, intake_drafts, grievances, incidents, incident_links, citizens, citizen_auth_tokens, officer_accounts, receipt_tokens, grievance_attachments, department_tasks, identity_vault, audit_logs, outbox_events, processed_messages. grievances stores routing, status, citizen link, department, timestamps, privacy and resolution. Attachments are metadata in PostgreSQL with S3 objects. There is no separate MCP database.

## Security
Backend citizen JWTs, scoped officer JWTs, draft capabilities and receipt capabilities are distinct. No external OAuth authorization server or external-account linkage exists. Public status reveals scrubbed case details by reference without ownership checks. MCP must validate a citizen session and check /api/citizen/grievances membership before returning status; anonymous external status is blocked until a read-only receipt verification endpoint is approved. Sensitive categories force masked relay. Never store raw audio or log capability tokens, citizen JWTs or complaint bodies.

## AWS
Verified AWS identity and running t3.small EC2 in ap-south-1. Existing media/static S3 buckets, intake/routing SQS queues and DLQs, CloudFront frontends, RDS and Redis/PgBouncer compose configuration. SSM online; SSH timed out. Recommend separate container on existing host, internal backend REST only, HTTPS ingress through existing routing after inspection; no blind infrastructure creation.

## Fresh-start data
Remove operational and historical cases, drafts, attachment objects, receipts, tasks, audits, outbox, processed messages, queue payloads and Redis caches. Retain department/category/taluka catalogs, playbooks and login configuration. The current deploy seeder reintroduces historical cases; disable history seeding persistently. Do not delete entire website buckets or unrelated media.
