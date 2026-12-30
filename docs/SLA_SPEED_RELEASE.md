# SLA delivery and agent latency release

## Application changes

- Both legacy SLA event types now have a dispatcher. Each processed event has a
  durable `DELIVERED` or `SUPERSEDED` receipt in `sla_notifications`. Delivery and
  acknowledgment commit together; failures roll back and retry before becoming
  visibly failed. No external email or text delivery is implied by an inbox receipt.
- Changed deadlines, superseded work rounds and completed work do not create
  current reminders. Replays preserve one receipt per event.
- Officer inbox access follows department, taluka and protected-incident access.
  Addressal can inspect delivery failures. The portal has a separate work-deadline
  reminder table using plain language.
- DeepSeek connections are reused within each process. Key failover shares the
  original timeout budget; non-retryable requests do not try every key.
- Planner/Judge default budget is 20 seconds instead of 8, capped at 40 seconds
  below the worker's 60-second lease. Vision/provider fallback shares the budget.
- Intake has a 40-second model-turn budget (maximum 45), rather than restarting
  the full timeout on every tool turn. Expiration retains the existing safe fallback.
- Fresh read-only category and taluka suggestions are included before the first
  model decision. They never select, confirm, file or resolve a complaint.
- No provider/model substitution, evidence-policy weakening or active-policy
  switch is part of this release. Existing Judge and work-order checks remain.

HTTP timeouts bound individual network operations and subsequent attempts;
these budgets are not a hard real-time guarantee against a provider that slowly
trickles response bytes. Measure full request latency separately.

## Deployment procedure

The previous stop/start release script is not used for this rollout.

1. Build an exact committed image while the existing application stays available.
2. Run image and full deterministic workflow gates in disposable cloud schemas.
3. Apply only additive migration `98l-sla-notification-delivery.sql` with a short
   database lock timeout. Never reseed or reactivate policies during this rollout.
4. `infra/docker/rollout_available.py stage` starts a candidate API on an unused
   port and checks its exact build through `/api/health`. The original API stays up.
5. Allow the new origin port only from CloudFront using a dedicated security
   group, preserving the existing application's network rules.
6. Save the previous distribution configuration and ETag privately, update only
   the API origin port, wait for CloudFront deployment, and verify public build
   health and endpoints. Both old and new APIs remain available during propagation.
7. Set `NIVARAN_ORIGIN_SWITCH_VERIFIED` to the exact commit and run the script's
   workers phase. Each replacement starts before its previous worker stops.
   Lease/fencing and idempotent delivery protect unfinished/retried jobs.
8. Publish the officer website's hashed assets before its HTML entry point.
   Sample public availability throughout. Verify actual SLA receipts, active
   policy and live case consistency, then run synthetic real-model cloud workflows.
9. Keep the previous API available through request draining and the rollback
   observation window. Record which image, origin port and worker containers
   are current. Do not run the old compose deploy command over this topology.

Rollback: keep/start the previous API on its original port, verify it locally,
restore only the API origin port using the current CloudFront ETag, wait for
propagation and verify public health. Restart the recorded previous workers if
needed. The new table is additive and can remain; never reverse the policy or
remove notification receipts as part of rollback. A deployment configuration
backup can contain origin settings, so keep it out of git and reports.

## Verification record

Local: 1,055 Python tests passed with 42 optional environment skips; all 40 React
browser tests passed; officer production build passed (existing chunk-size
warning remains). Three additional rollout-order tests passed. Database tests
cover idempotent delivery, rollback/retry, exhausted retry, malformed audience,
stale deadlines/rounds/workflow, completion and scoped portal access.

Cloud rollout, real-model timings and final backlog counts will be appended
once verified. Passing a small synthetic sample is not an accuracy percentage
or government production certification. Remaining actual missing-answer and
service-overdue work must be handled through citizen/officer workflows.
