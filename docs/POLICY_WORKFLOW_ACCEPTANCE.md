# Policy shifts and full workflow acceptance

This verification uses real HTTP endpoints, PostgreSQL transactions, background
worker implementations and React portals. All model decisions are explicit
fixtures or deterministic rules. No live LLM calls are made by this suite.

## Reproduce locally

Run from the repository root with the existing loopback PostgreSQL fixture:

```sh
.venv/bin/python scripts/verify_policy_workflows.py \
  --database-url postgresql://nivaran_phase2_test@127.0.0.1:55439/nivaran_policy_test
```

The suite creates its own random schema, seeds the original V1 data including
800 history records, runs one API and separate React development servers, then
stops those processes and removes its own schema. It does not change deployed
policies or the existing local app database. Reports and logs are under ignored
`.local/policy-workflow-checks/`. A backend-only mode uses `--skip-browser`.

## What passed

| Scenario | Verified result |
| --- | --- |
| V1 startup before any snapshot | Intake, filing and enrichment retain D001 and the original five-day pothole SLA even when policy runtime is enabled. |
| Live V2 activation | The same Nanded complaint changes to D021 and four calendar days from its original submission. Landmark is required. |
| Four invalid V3 uploads | Duplicate ID, unknown department, unknown field and unsafe closure are rejected. V2 and its live-case decisions remain unchanged. |
| Actual policy upload form | The browser rejects the invalid V3 CSV, then previews valid V3 without activating it until Apply. |
| Live V3 activation | The same complaint has a two-day SLA and adds the access-blocked question. |
| Live V4 activation | The same complaint has a three-day SLA and adds days-seen. Original ID, submission date and all 800 historical records are retained. |
| Agent data availability | Fresh intake catalogs contain 40/50/60 categories; planner department context reads the active version and effective route. |
| Existing browser sessions | Citizen and Addressal portals use the running backend under each version without an API restart. All three department role portals load under V4. |
| Duplicate activation | Repeating activation does not create another work order. |
| Backward switch | V4→V2 and V4→V3 are rejected; the specified workflow is forward-only. |
| Work in flight during a policy shift | A V2 submission awaiting judging is superseded safely by V3. The old Judge result cannot close it; old-task resubmission is denied; new required answers are requested. |
| Agent-led repair | Citizen→intake→enrichment/routing→planner order→Duty acceptance→Judge revision→corrected submission→PASS→citizen confirmation→closure. |
| Direct informational resolution | A valid approved notice answers the schedule question, creates no repair order and waits for citizen confirmation. Untrusted model draft text cannot replace the verified notice. |
| Addressal-led escalation | Addressal assigns work; actual Duty/Supervisor/Senior accounts act on the same order. Simulated missed deadlines notify each next level and finally Addressal intervention. Judge verification, Addressal approval and citizen confirmation complete the case. |
| Timer idempotence | Before-deadline scan does not escalate; exact deadline advances once; repeating that trigger does not advance again. Original complaint age/deadline is preserved. |

The Judge reviews submitted work. Policy evaluation and activation perform policy
recalculation. They are separate existing components. Workflow-version checks
prevent stale Judge results from authorizing closure after a policy transition.

## Fixes found through these tests

1. Enrichment assumed an active snapshot existed whenever the runtime flag was on.
   It now uses the locked active snapshot only when present and retains legacy V1
   SLA calculation before V2 activation. A real PostgreSQL regression covers this.
2. Official-notice contracts still limited IDs to V1. They now use the shared
   policy-aware category/department types, including exact server-owned version
   context validation. This accepts vocabulary without granting closure authority.

## Other regression evidence

- Expanded Python regression: 1,035 passed, 42 optional environment skips.
- Existing manual/agent system workflows: 5 + 6 passed.
- Separate official-notice fixture suite: 25 passed.
- React acceptance: 37 passed.
- New V1 enrichment and notice-contract regressions: 9 passed (included above).
- New verifier modules pass Ruff formatting/lint checks.

Local activation timings were approximately 27 ms for V2, 44 ms for V3 and
48 ms for V4 on this small fixture. These are endpoint durations, not production
capacity guarantees. Per-request timings are recorded in the private report.

## Cloud gate

`infra/docker/release_verified.sh` runs the built image's existing disposable-schema
verification and the backend workflow suite before pausing live application
services. The latter requires an explicit remote-schema flag, binds its temporary
API to loopback inside the container, strips live model credentials, uses mock
providers, disables external delivery and creates/removes only a random test
schema. Browser tests run separately against isolated local React servers.

This establishes tested behavior on these scenarios, not universal classification
accuracy, real repair quality, external notification delivery or government
production acceptance. Earlier infrastructure-readiness gaps remain in
`END_TO_END_VERIFICATION.md`.

## Deployed result

Implementation `89e95bfe4d106c78daf308e7f0eafdb54329bfa8` is deployed on `phase5ui`.
The complete backend workflow gate passed inside the cloud-built image against a
disposable RDS schema, which was then removed. Live V4 remained active with no
repeated policy transition. API health reports the exact release commit; active
policy/history/ownership/inbox/delivery endpoints passed authenticated read checks.
API, planner, Judge and existing workers are running. Both React builds were
published again and live asset/catalog checks were performed separately.

A SQLAlchemy-style database URL initially stopped the candidate before rollout.
The verifier now normalizes it and uses a generic invalid-configuration error.
A diagnostic exposed the previous database credential; it was rotated, all runtime
consumers synchronized, database reads checked and old-credential rejection verified.
Officer/citizen passwords were unchanged. Complete release diagnostics stay in
private host logs; printed failure excerpts redact connection credentials.

Judge and Agent 1/planner implementation files were not changed in this release.
Their existing fixture option replaces the model response only during tests.
Checklist loading, evidence prechecks, workflow fencing and result application
use the normal worker code. These results establish workflow behavior with
controlled decisions; they do not measure the models' judgment accuracy.
