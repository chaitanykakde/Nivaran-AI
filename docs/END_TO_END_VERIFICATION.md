# Full workflow verification

Scope: React citizen and officer portals, API, PostgreSQL, intake/enrichment,
routing/planner, department actions, judge, policy runtime and escalation.
Native Flutter and real external communications are excluded.

## Single complaint from intake to closure

The isolated local V4 demonstration filed `GRV-2026-000006`, incident
`INC-2026-001609`, for irregular water supply. The executing department was D002.

| Step | Verified outcome |
| --- | --- |
| Citizen intake | Existing intake agent classified C004 and required current V4 answers. |
| Explicit confirmation and lost-response retry | Durable submit returned the same reference twice, with only one grievance. |
| Enrichment and routing | Actual enrichment and active policy selected the executing department. |
| Human coordination | Addressal dispatched one order; the actual Duty login accepted it. |
| Duty deadline missed | Injected clock advanced responsibility to Supervisor and delivered an in-app update. |
| Supervisor deadline missed | Senior received responsibility and could record interim action through the same department API. |
| Senior deadline missed | Addressal received the intervention alert. |
| Duplicate watchdog processing | Repeating each exact deadline did not advance again. |
| Completion and verification | Senior submitted a documented work note; actual judge worker applied an explicit offline PASS fixture. |
| Addressal decision | Addressal approved the submitted work; citizen status became RESOLVED_PENDING_ACK. |
| Citizen acceptance | Citizen confirmed closure. Original dates, case identity and single work order were preserved; public output excluded private escalation/answers. |

Run `scripts/verify_full_local_workflow.py` only against the named loopback fixture.
It pauses and restores the background local worker to avoid races with model
fixtures. It never advances the machine clock or edits original deadlines.
Models are deterministic fixtures, not proof of model accuracy or physical repair.

## Broader checks

| Check | Result |
| --- | --- |
| Offline regression plus isolated transparency DB and local public API | 1,026 passed, 42 optional environment skips |
| Existing manual incident system tests | 5 passed |
| Existing agent-assisted incident system tests | 6 passed |
| Official notice collection/publication/resolution | 25 passed with separate local fixtures |
| React API contract tests | 10 passed |
| React browser acceptance | 37 passed, including all three role-forwarding and mobile layout checks |
| V2/V3/V4 supplied independent policy examples | 8,000 each; 24,000 total; zero mismatches or invalid inputs |
| Disposable-schema release verification | Passed V4 activation, receipt recovery and escalation/inbox checks |
| Department real login and portal smoke checks | Duty, Supervisor and Senior passed; central-only ownership controls denied |
| Frontend builds | Both React builds passed; existing admin bundle-size advisory remains |

Additional role tests exercise each level's actual work actions, denial of other
departments and central assignment access, protected-case rejection, stale
forwarding rejection and preservation of independent completed work.

## Issues corrected during verification

- Updated the old transparency test schema with the existing superseded-task column.
- Updated the disposable incident test database before exercising new login data.
- Raised the rate limit only for the loopback synthetic launcher, where repeated
  browser/API test sessions share an IP; production throttling remains unchanged.
- Fixed populated follow-up tables widening the mobile department grid. All three
  responsibility designations were checked with real local inbox data.

## Limits before wider government use

This verifies a working workflow and preserves existing permission boundaries.
It does not establish government production acceptance. Remaining evidence includes
real staff assignment/credential distribution, larger multilingual model/evidence
trials, external notification delivery if required, realistic concurrent load,
backup restoration, operational rollback exercises, security/privacy review,
accessibility and citizen/officer pilot acceptance. No readiness percentage is claimed.
