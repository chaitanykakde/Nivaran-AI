# Current deployment status

Dashboard-call backend update: `webCall` is now accepted alongside inbound phone
calls. Image `nivaran-vapi-webcall:512cf1680497` is deployed; authenticated synthetic
webCall checks through public HTTPS passed auth, intake, idempotency, isolation,
fresh consent and submission-disabled enforcement. 152 focused tests pass (35
adapter tests). The previous adapter container is retained as
`nivaran-vapi-adapter-rollback-512cf1680497`. API/MCP health passed before and after.
Chrome MCP remains unavailable/unregistered in the current session; dashboard
credential/tool setup is not completed or claimed. No real call was made.

Branch: `phase-four-test`. No push has been made. Submission is disabled and no real
Vapi call or grievance has been created. This status supersedes the original
staging-only result; the public path is not considered verified until noted below.

## Completed

- Local adapter, privacy/capability isolation, independent explicit-consent guard,
  expiry and idempotency, default-off submission switch, and isolated validation stub.
- 151 focused offline tests passed, including 34 adapter tests. An independent review
  found no blocking defect for submission-off validation mode.
- Updated image `nivaran-vapi-stage:f640eae10897`, image ID
  `sha256:52477cf39c52f465f5fef771c79238ddf9cf6f52cbc523673761c0f2b0d84847`, built and
  smoke-tested on the existing EC2 without modifying the API/MCP stacks.
- Dedicated webhook credential generated privately **on the EC2 host**, held only in
  root-readable `/opt/nivaran/vapi-private/runtime.env`. Its value is not in source,
  SSM command arguments/output, deployment JSON, or this report.
- Running adapter `nivaran-vapi-adapter`: host networking, private interface
  `172.31.42.122:8002`, one worker, memory/CPU limits, no access logging.
- Running stub `nivaran-vapi-intake-stub`: host loopback `127.0.0.1:8003`, no real
  database, no real complaints, and a confirm route that always rejects submission.
- On-host HTTP synthetic checks passed: authentication, start/reply/edit/review,
  replay, call isolation, final-transcript consent and submission-disabled enforcement.
  These are synthetic webhook messages, not actual Vapi transcriber delivery.
- Existing API and MCP `/health` checks remained `ok` at checkpoints.

## Approved private-origin infrastructure

The user explicitly approved these changes after reviewing the no-domain alternative:

- Reuse EC2 `i-055611921a41c2d79`, VPC `vpc-06cb43eec2f8ca028`, subnet
  `subnet-05cd0c9b3f7a37bde`, and CloudFront distribution `EGDRO5Y4ASZ3F`.
- CloudFront VPC origin `vo_HitRyALqVfXDIZL7hYmbSI`, name
  `nivaran-vapi-existing-ec2`, **Deployed**.
- AWS-managed service-linked role/network interface/security group for the origin.
  Managed group: `sg-0d2cace02c6bc1cb3`.
- Added rule `sgr-029fa5bb525424a58` to existing host SG `sg-0efe69ecfff8f5f4c`:
  TCP 8002 **only** from that managed group. No public CIDR or public 8002 rule added.
- Live exact viewer path: `https://dq8boqvd8dkmu.cloudfront.net/webhooks/vapi`.
  HTTPS terminates using the existing CloudFront certificate; CloudFront reaches
  the host over the AWS private-origin connection, avoiding public cleartext transport.
  No new domain, certificate, VPC, EC2 instance, load balancer, NAT gateway or API
  Gateway was purchased/created. The existing subnet's routes and existing API/MCP
  ingress rules are preserved.

Read-only discovery found no issued ACM certs in Mumbai/Northern Virginia, no Route53
zones or legacy IAM server certs, and no installed host TLS proxy/certificate at the
inspected paths. Route53 Domains listing is unsupported for this Free Tier account;
no account upgrade was attempted. A CloudFront private origin removes this domain gate.

## Remaining gates

1. Public edge checks passed: unauthenticated HTTPS POST **401**, plain HTTP POST
   **403**, existing API reference route **200**. CloudFront reports Deployed; all
   prior eight behaviors/default/TLS settings were preserved. Authenticated synthetic
   HTTPS verification **passed** against the isolated stub: start/reply/edit/review,
   replay, call isolation, fresh final consent and submission-disabled enforcement.
   Zero real calls and zero real grievances were created.
2. The Google challenge cleared and native Chrome control now works. The Vapi MCP
   integration is still not connected. Browser inspection verified org
   `90be9646-d7bb-4f96-92d4-679927edad49`; this actual org is now allowlisted on-host.
3. Reuse the existing assistant and five published tools. A saved Custom Bearer
   credential is not yet available. The browser credential-handling policy requires
   the user to enter/save the new credential manually; its token must match the
   protected on-host value. Set assistant/tool server URLs, verify 45-second timeouts,
   and subscribe `tool-calls`, `transcript`, `status-update`, retaining artifacts off.
4. Actual authenticated Vapi final-transcript delivery/timestamps remain unverified.
   No real call is authorized. Keep the live adapter on the stub and submission off;
   separately approve a controlled test before enabling real registration.
5. Commit/push only `phase-four-test` once the requested work is complete. No main or
   other branch is to be pushed.

Browser-control access became unavailable before credential setup could finish.
No unauthenticated tool or assistant configuration was published. The existing
tools still require the saved credential, endpoint URL and verified timeout before
attachment/publication. The AWS endpoint is live in **stub validation mode**, not
production grievance-registration mode.

Existing assistant: `e65e7e15-ecf0-49d5-8f11-e7464a3e8e4b`. Existing tool IDs verified
from the dashboard (the v2 labels are versions, not function-name suffixes):

| Function | Existing tool ID |
|---|---|
| nivaran_start | f42daec5-06bb-4e4a-a710-4cd1424847e1 |
| nivaran_reply | b2433069-c813-486d-bd11-b75f7e011cf3 |
| nivaran_edit | 24058f6f-4a8a-40bf-a54b-b2b452a520b7 |
| nivaran_review | 5f1706cf-3ac8-48f9-91b8-21f05d8f496d |
| nivaran_confirm | f80e6148-4895-41e5-a716-0be6c33f9fa4 |

## Rollback and private files

Local full CloudFront/ETag snapshots and resource proposals are under ignored,
permission-restricted `.local/vapi-deployment-private-origin/`; do not commit them.
`ops/activate_private_route.py --rollback` removes only the Vapi path/origin from the
**latest** distribution config, preserving concurrent unrelated route changes.

After that change is Deployed, stop/remove only the two Vapi containers, revoke only
`sgr-029fa5bb525424a58`, and remove the VPC origin once detached. Do not delete the
AWS-managed security group/role manually while CloudFront uses them. Retire the
dedicated credential after it is no longer referenced; do not delete API/MCP images,
containers, credentials or data. Stopping the adapter destroys ephemeral call state.

AWS credit balance was approximately USD 133.11 at the initial inspection. Private
origins have no separate feature fee, but existing instance/traffic/AI usage can
consume finite credits. Vapi usage/voice/transcriber costs are separate; no live call,
purchase, upgrade, billing change or paid service has been activated by this work.
