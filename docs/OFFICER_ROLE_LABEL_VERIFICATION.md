# Officer portal names and approval workflow

The existing department permission code stays `OFFICER`. Account designation
controls the displayed Duty Officer, Supervisor or Senior Officer label. The
Addressal Officer remains the central `RESOLVING_OFFICER` role.

## Changes

- A shared role-label helper drives the department workspace, legacy account card,
  follow-up timeline and account-switcher groups.
- Each department now has separate Duty Officer, Supervisor and Senior Officer
  choices in the sign-in selector; all continue into the existing shared portal.
- Removed visible Department Officer and Department Resolver Officer role labels.
- Citizen tracking shows the exact role names; top-level intervention explicitly
  names the Addressal Officer instead of implying it remains with Senior Officer.
- Updated the central-only access error without changing its permission checks.

## Verification

- Both React production builds passed (existing admin chunk-size warning remains).
- All 40 React browser tests passed, including three exact account-designation
  checks, account-switcher role groups, escalation forwarding and citizen tracking.
- Expanded Python suite: 1,042 passed, 42 optional environment skips.
- Disposable-schema real API/database/browser acceptance passed V2/V3/V4 updates,
  role labels for actual signed-in accounts and the simulated missed-deadline chain.
- The visual Judge recommendation remained pending human approval. A department
  account's approval attempt returned 403. The actual Addressal browser opened
  the incident, filled the resolution note and approved it. The same case reached
  awaiting citizen confirmation, then CLOSED only after the citizen confirmed.

Model verdicts in this workflow test are controlled fixtures. The human approval
is an explicit synthetic test action; it does not assert that deliberately chosen
demo photos establish a real repair. Live-model limitations remain recorded in
`LIVE_MODEL_WORKFLOW_VERIFICATION.md`.

## Deployment

Implementation `f876e442c1a37382a3082056afce0d90b8991e03` was pushed and deployed.
The cloud image passed the backend workflow gate before switching services.
V4 remained active. Live health and policy/ownership/inbox/delivery read checks
passed, and API/planner/Judge workers are running. Both React portals were
published; the live account selector shows 28 Duty Officer choices, 28 Supervisor
choices and 28 Senior Officer choices with no legacy role labels or page errors.
Deployed role names changed; existing login names and permission codes did not.
