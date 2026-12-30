# Current Nivaran workflow

This is the policy-aware workflow, including the officer hierarchy and human
approval changes. It supersedes older diagrams that show one fixed department
directory or a generic Department Officer role.

## Citizen to closure

```mermaid
flowchart TD
  Citizen[Citizen describes the issue] --> Scrub[Remove identifying text before AI processing]
  Scrub --> Intake[Intake Agent understands the issue and location]
  Policy[(Selected policy snapshot)] --> Intake
  Intake --> Fields{Required details complete?}
  Fields -- No --> Questions[Ask the current policy questions]
  Questions --> Intake
  Fields -- Yes --> Confirm[Citizen reviews and explicitly confirms]
  Confirm --> Save[Save grievance and private receipt]
  Save --> Memory[Enrichment: related cases and past outcomes]
  Memory --> Router[Current policy: department, review, privacy and deadlines]
  Policy --> Router
  Router -- Human review required --> Addressal[Addressal Officer reviews and assigns]
  Router -- AI eligible --> Planner[Agent 1: plan work or answer from an approved notice]
  Planner -- Eligible matching official notice --> Answer[Answer with the verified source; no repair order]
  Planner -- Field work needed --> Duty[Department Duty Officer]
  Planner -- Uncertain or unavailable --> Addressal
  Addressal --> Duty
  Duty -- Missed deadline or forwarded --> Supervisor[Supervisor]
  Supervisor -- Missed deadline or forwarded --> Senior[Senior Officer]
  Senior -- Unresolved after the final window --> Intervention[Addressal Officer intervention]
  Duty -- Completed work and proof --> Judge[Judge checks proof against Agent 1's saved checklist]
  Supervisor -- Completed work and proof --> Judge
  Senior -- Completed work and proof --> Judge
  Intervention --> Duty
  Judge -- Proof insufficient --> Revision[Request revised work or proof]
  Revision --> Duty
  Judge -- Visual pass or human approval required --> Approval[Addressal Officer checks and approves]
  Judge -- Eligible documented pass --> Ack[Ask citizen to confirm the outcome]
  Approval --> Ack
  Answer --> Ack
  Ack -- Citizen confirms --> Closed[Closed]
  Ack -- Citizen disputes --> Reopen[Reopen and reassess under the current policy]
  Reopen --> Router
```

The hierarchy is conditional. A case does not need to pass through Supervisor
and Senior Officer if the Duty Officer completes it correctly. The Addressal
Officer remains the central human reviewer; the three department positions
share the department work portal and its existing actions.

## Responsibilities

| Part | What it does | What keeps the outcome safe |
| --- | --- | --- |
| React citizen portal | Collects the description, location, optional photos and policy answers; displays progress, review and receipt | The citizen explicitly confirms filing; silence is not consent |
| Intake Agent | Understands language and chooses category/location using fresh read-only suggestions and tools | Suggestions never choose or file on their own; exact fields and privacy are validated by current rules |
| Source adapters | Website supplies WEB; email supplies EMAIL; Telegram supplies TELEGRAM; MCP supplies MCP; voice supplies VOICE; existing APP/WHATSAPP remain valid | The citizen is never asked which adapter they are using; a source tag does not grant authentication or extra access |
| Policy service | Stores immutable snapshots and activates valid forward versions atomically | Rejects bad identifiers, references, fields and unsafe rules; activation does not require an LLM |
| Enrichment and case memory | Finds related incidents, history and useful precedents | Protected records and unsupported precedents stay restricted |
| Policy router | Chooses executing department, review lane, privacy and deadline | The current snapshot and local rules take precedence over a legacy directory default |
| Agent 1 / Planner | Plans one or more work orders and a verification checklist, or answers from an eligible official notice | It cannot invent notice authority, bypass review/privacy, or close a physical repair from an unsupported statement |
| Addressal Officer | Reviews required/uncertain cases, assigns work, intervenes when necessary, approves work requiring human confirmation | Department accounts cannot approve their own visual completion |
| Duty Officer | Handles the department's assigned work and submits the completion note and proof | Existing work-order scope and proof checks still apply |
| Supervisor / Senior Officer | Take responsibility when work is forwarded or the relevant timer expires | Ownership changes are recorded; the service deadline is not reset to hide delay |
| Judge | Compares actual submitted proof with Agent 1's saved checklist and the current evidence policy | Rejects invalid/reused evidence; visual passes remain advisory until Addressal approval |
| Citizen decision | Confirms closure or disputes the result | A dispute reopens the same case and retains history |
| SLA watchdog and outbox | Records approaching/overdue work and processes durable officer inbox reminders | One receipt per event; failed delivery retries; old deadlines/returned work are explicitly superseded |

## When the selected policy changes

| Affected area | Behavior |
| --- | --- |
| Questions | Required field definitions and missing-answer prompts follow the selected category/version |
| Routing | Recalculate the responsible department using category, locality and review rules |
| Deadlines | Recalculate from the original submission time, not from activation time |
| Review and privacy | Apply current restrictions and preserve protection; policy updates do not authorize disclosure |
| Proof and escalation | Use the selected evidence requirements and escalation windows |
| Existing work | Retain history; supersede affected stale work and fence stale agent/Judge results |
| Missing answers | Request a citizen follow-up; never invent information to make a case appear complete |
| Agent access | Intake, routing, Agent 1 and Judge use policy context rather than a fixed old 20-department assumption |

Live V4 is not switched backward for testing. V1→V2→V3→V4 tests run in
disposable cloud schemas, including redacted structural copies of actual open
cases. Deterministic policy correctness and LLM interpretation accuracy are
separate measurements.

## Public graph and logs

- [Public workflow graph](https://d397u3xd8kh7nq.cloudfront.net/public/telemetry):
  search by grievance or incident number, then view recorded public events.
- [Public AI logs](https://d397u3xd8kh7nq.cloudfront.net/public/ai-logs): published
  case traces and explanations.
- [Citizen intake](https://dq8boqvd8dkmu.cloudfront.net/report).
- [Officer portal](https://d397u3xd8kh7nq.cloudfront.net).

The graph's architecture guide describes available paths. A highlighted step
requires recorded events; it does not claim that every depicted path occurred.
The synthetic test deployment publishes every filed case, including protected
ones, under its grievance number (`NIVARAN_TELEMETRY_UNMASK_TEST_CASES=1`). Set that
to 0 before real citizens file: protected cases then appear only under an anonymous
`ANON-` reference and searching their grievance number returns nothing. Names,
contacts and complaint text are never published in either mode. Without `NIVARAN_TELEMETRY_PUBLISH_ALL_TEST_CASES=1`, only explicitly
published cases are searchable. Receipt and officer access controls are unchanged.

## Remaining operational acceptance

Handle actual missing citizen answers and overdue field work; verify the pending
citizen-email path; perform broader labeled AI accuracy and concurrent-load
testing; complete recovery, access/retention and government operational approval.
These cannot be replaced by synthetic workflow tests.

See [cloud verification](CLOUD_WORKFLOW_VERIFICATION.md) and
[SLA/speed release verification](SLA_SPEED_RELEASE.md) for measured results and
the deployment limitations.
