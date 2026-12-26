# Grievance handling and release plan

## Ownership

| Component | Input | Output |
| --- | --- | --- |
| 1 Intake agent | Citizen text or voice, reference catalog | Confirmed report, suggested department, category and location evidence |
| 2 Enrichment | Confirmed report | Related incidents and historical precedents, with each grievance retaining its own ID |
| 3 Rules router | Enriched report and policy | AI or human lane and an auditable reason |
| 4 AI resolver | Eligible case and an approved action | Verified action result, or escalation with the attempted action and reason |
| 4 Resolving Officer | Human queue and AI escalations | Clarification, central resolution, or authorized department work order |

Department officers act on released cases. Completing the work requests citizen confirmation where policy permits. A dispute returns to human oversight. A Resolving Officer can review AI activity and correct or reopen cases with an audit record. Reopening a case and reversing a completed external action are separate operations.

## Implementation order

1. Add the central role and preserve installed accounts. Keep existing cases and work orders intact. Mark newly filed department suggestions as pending assignment and enforce this restriction in list, detail and attachment access.
2. Remove the routing model call. Keep policy, location, confidence and dispute checks deterministic. Require an applicable approved action before a new case enters the autonomous lane. No department dispatch or task creation on central intake.
3. Release a case through one transaction that locks it, validates permissions and department, creates the work order, updates assignment and state, and writes dispatch and audit records. Duplicate requests must produce at most one active order.
4. Add the central review views using the existing React portal. Show human and AI cases, recommended versus assigned department, activity, and available actions. Audit overrides and preserve the initial AI decision.
5. Integrate a department-approved executor behind an allowlist. Use an idempotency key, a completion receipt and read-back verification. Missing capability, timeout without a verified result, mismatched read-back, or sensitive policy routes to human review. Use a separate synthetic adapter for judging.
6. Add pre-deadline risk warnings based on deadline slack and comparable resolution times. Keep risk separate from actual breach. Deduplicate notices per case and risk episode. Publish synthetic trace links covering intake, evidence, route, authorization, and result.
7. Apply additive migrations and deploy to staging in a coordinated release. Pause old writers and workers during cutover. Validate existing assigned cases and new pending cases before resuming. Keep the database and its existing history.

## Review scenarios

| Scenario | Expected result |
| --- | --- |
| Missing location, ambiguous category, voice mistranscription | Intake requests clarification. Explicitly uncertain but fileable cases go to human review. |
| Sensitive, identity-hiding, misconduct or compound case | Human review with scoped access. No autonomous close. |
| Duplicate reports across languages | Individual receipts preserved. Incident grouping does not grant department access. |
| Unassigned case requested by department via direct ID, attachment, or queue | Server denies access. |
| Field case routed to human | No work order exists until central authorization. |
| Two reviewers assign the same case concurrently | One active order and one release event. |
| Invalid department or database failure mid-release | No partial assignment, work order, or dispatch. |
| Approved digital action succeeds | Verification recorded before requesting citizen confirmation. |
| Action times out, returns conflicting result, or is retried | Idempotent attempt, no false completion, human escalation for an unverified outcome. |
| Citizen disputes or officer reopens an AI-handled case | Original decision remains in the audit trail and the case returns to human oversight. |
| Case is at risk before due date | One proactive alert with a reason. Only overdue cases receive a breach event. |
| Anonymous case or older signed-in case | Existing receipt and ownership rules continue to apply. |
| Officer permissions change | Test queue, direct API, photos, task mutation and case reassignment under each role. |

## HackFusion and pilot acceptance

Record fresh routine, sensitive and duplicate or escalation scenarios. Include a verified digital action, a pre-deadline SLA alert, and judge-accessible synthetic traces. For a government pilot, establish approved actions and rollback ownership with the department, run accessibility and security review, and keep production traces private. Measure queue latency, assignment conflicts, outbox retries, and time to human takeover before enabling wider automation.

## Local rollout notes

New submissions store the proposed department and a pending-assignment flag in grievance metadata. The existing non-null department column remains compatible with the catalog and reporting. Existing rows without the flag keep their previous department visibility. The central role is added by migration 94 and can be provisioned in a synthetic environment with `RESOLVING_OFFICER_SEED_PASSWORD`. Production accounts should be provisioned individually.

The current at-risk watchdog records a deadline-window warning. Historical and backlog-based prediction and reviewer-facing alert delivery require additional integration. An explicitly enabled synthetic executor supports pre-authorized public directory corrections. Ordinary new cases go to the central human queue until a real department executor is approved and integrated.

## Hackathon verification

The released officer case list exposes an SLA at-risk filter. The watchdog records one warning per grievance and deadline, using the typical resolution duration of eligible historical precedents when at least two are available, or the deadline window. A warning is separate from an actual breach.

The live synthetic release run verified AI directory correction and citizen confirmation on GRV-2026-000008, an officer-visible pre-deadline warning with repeat-scan deduplication on GRV-2026-000009, and mandatory protected human review with no work order on GRV-2026-000010. The AI executor was enabled only inside the scoped test process. It required a server-side authorization for the synthetic case and did not access any real department directory.

To reproduce the checks, run `scripts/test_hackathon_workflow.py` inside the backend runtime with database access and the local API available. Use a synthetic environment or an explicitly authorized synthetic run on the shared environment. The script outputs a JSON evidence record on its final line.

To publish judge traces, provide credentials for a dedicated synthetic-only Langfuse project to `scripts/publish_hackathon_traces.py` using `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and the project's Langfuse base URL. Install the Langfuse SDK in the publishing environment. The script reads only the evidence JSON and publishes an allowlisted reconstruction of the verified steps, not raw application traces. Verify the returned links in a signed-out browser.
