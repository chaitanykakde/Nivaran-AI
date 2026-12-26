# AWS deployment

## Discovered environment
Existing ap-south-1 EC2 t3.small runs API, seven workers, Redis and PgBouncer. It has about 1.9 GiB RAM and limited headroom; swap is enabled. RDS PostgreSQL, media S3, SQS intake/routing queues and DLQs already exist. Citizen CloudFront HTTPS serves Flutter with an uncached /api/* backend origin. Direct SSH used an obsolete saved IP; Systems Manager provides reliable host access.

## Selected layout
Run `docker compose -f municipal-grievance-mcp/docker-compose.yml up -d --build` on the existing host after supplying a root-readable `.env`. The MCP container joins the current backend network and uses an isolated persistent Redis volume. Expose port 8001 only to CloudFront’s managed origin prefix list. Reuse CloudFront’s existing HTTPS certificate and domain, without creating DNS, ALB, ACM or compute resources.

Routes: /mcp*, /.well-known/*, /authorize, /token, /register, /revoke and /connect go to the MCP origin. Preserve /api/* and all existing static/officer routes. Cache is disabled and Authorization, query parameters and required headers must be forwarded. `deploy/configure_cloudfront.py` previews an existing distribution update; pass explicit resource IDs and --apply to apply. It saves the previous config for rollback. Restrict origin Host values using MCP_ALLOWED_HOSTS; do not disable DNS rebinding protection.

## Secrets and runtime
Encrypted SSM SecureString parameters `/nivaran/integration/mcp` and `/nivaran/integration/email` supply runtime configuration. EC2 role access is scoped to those two parameters and the single temporary deployment artifact. The user explicitly approved that IAM grant after automatic review required it. Retrieve via instance-profile credentials, not the SSM host-management role’s shell credential file. Runtime .env files are chmod 600, never bundled into source or web assets. Keep MCP_CONFIRMATION_SECRET persistent across container restarts; changing it invalidates OAuth state. Brevo sender must be verified.

## Release and checks
Run Python suites, Flutter analysis/tests/web build and admin build. Stage code without secrets; archive old source and image before changing runtime. Apply only the new email trigger migration with the existing direct RDS connection and normalize SQLAlchemy DSNs. Rebuild the backend for notifier/outbox changes. Start MCP and verify container health, HTTPS OAuth metadata, unauthenticated 401, tools/list, catalog invocation, account connection, confirmation and owner-only status. No registration tests should write production grievances. CloudFront deployment propagation is asynchronous.

Keep Docker restart policies and health checks enabled. Monitor container restart count, memory, Redis persistence, SQS DLQs, outbox PENDING/FAILED age and Brevo acceptance. Provider message acceptance does not prove inbox delivery; Brevo delivery/bounce webhooks are a separate follow-up. Docker logs contain action names and opaque actors, not tokens or complaint text. Add CloudWatch alarms through the existing logging configuration before an operational SLA is promised.

## Fresh start
Stop API and all case-writing workers before running `scripts/reset_grievance_data.py --execute --confirm-database nivaran --purge-queues --delete-attachments`. Review its preview first. It truncates an explicit case/history/audit/outbox allowlist without CASCADE, deletes only grievance attachment objects, and purges configured grievance queues. Flush the existing grievance Redis cache and restart processes to clear in-process caches. Retain catalogs, playbooks, login accounts and static websites. Set SEED_INCLUDE_HISTORY=0 persistently so later deployments cannot repopulate history. Citizen receipt storage uses a new data epoch to discard old local receipts on app load. Account/browser sessions on devices cannot all be remotely erased; case caches refresh from the empty backend.

## Rollback
Stop the MCP compose project; remove only its CloudFront paths and origin using the saved distribution config with a fresh ETag. Revoke its port-8001 ingress rule. Restore prior backend source/image and restart API/outbox if needed. Do not restore historical seed data after the requested deletion. The additive email trigger can be dropped with `DROP TRIGGER citizen_status_email ON grievances`; pending email events remain auditable. OAuth volume loss requires account reconnection.

## Cost
No additional EC2, RDS, ALB or public certificate is provisioned. Incremental fixed compute cost is $0 while the existing instance has capacity; CloudFront requests/transfer, SSM/KMS use and small Redis disk growth remain usage-dependent. Brevo account inspected has a 300-send daily free quota. This is an incremental architecture estimate, not a quote for the entire existing AWS bill. Sustained growth may require a larger instance or separate managed service and a fresh pricing review; no such upgrade was applied blindly.
