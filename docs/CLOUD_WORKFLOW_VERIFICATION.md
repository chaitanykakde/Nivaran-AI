# Cloud workflow verification and next improvements

Verified on 30 December 2026. Application release: `f876e442c1a37382a3082056afce0d90b8991e03`.

The deployed application is running. The checks below found working policy
updates, dynamic intake questions, Agent 1 decisions, escalation and completion
approval. They also found outstanding operational work. This is **not a claim
that every complaint will be answered correctly or that government production
acceptance is complete**.

## Where the tests ran

| Area | What was tested | Protection for existing citizens |
| --- | --- | --- |
| Public citizen and officer websites | Actual CloudFront pages, built assets, browser errors, reference categories and officer names | Read-only browser checks |
| Actual application database | Current V4 rules against every open, nonhistorical grievance; ownership and queue counts | Repeatable-read, read-only transaction; no citizen text or answers in the report |
| Cloud backend workflows | Same deployed backend image and cloud database server, with a separate API and disposable schema | Synthetic complaints and officers; schema removed afterward; external citizen delivery disabled |
| Real agents | Actual configured intake, Agent 1 and Judge model calls inside that isolated cloud workflow | Synthetic inputs only; no actual citizen complaints sent for this exercise |
| Policy transition timing | V1 → V2 → V3 → V4 in the isolated cloud schema, including redacted structural copies of the 60 actual open cases | No active production policy switch; no production case updates |

The live policy stayed **V4**. Backward activation is deliberately blocked, so
switching the live system back to V2 just to test it would be inappropriate.
The isolated cloud tests exercise the same implementation without modifying
live grievances. They do not prove a real production activation under peak load.

No running application service was restarted or replaced during these checks.
The additions accompanying this report are verification scripts, not changes to
the deployed application runtime. The application release above was already
deployed. These checks did not introduce a new runtime deployment.

## Results by workflow

| Workflow | Verified result | Important limit |
| --- | --- | --- |
| Policy validation | Four invalid V3 uploads rejected: duplicate identifier, unknown department, unknown field and unsafe closure rule | Controlled invalid inputs; not every possible corrupt file |
| Policy activation | V2, V3 and V4 activate atomically; repeat activation is idempotent; backward switches rejected | Changes exercised in the cloud test schema |
| Existing complaint update | Department and deadline follow the selected rules; original submission time and history retained | Closed historical cases are outside the 60-open-case replay |
| Agent data after switching | Fresh policy catalog and required fields reach the workflow; stale V2 Judge results and old department tasks are blocked after V3 | This verifies policy grounding and stale-result protection, not universal LLM accuracy |
| Intake questions | Real intake under V2 exposes `landmark`; V3 adds `access_blocked`; V4 adds `days_seen` for the tested road category | These are that category's fields, not the fields for every category |
| Missing answers | Required policy questions appear; skipping attachments cannot bypass missing policy answers | Existing missing answers require citizen follow-up; they were not invented |
| Normal repair | Real Agent 1 creates the appropriate department work order and saves its checklist | Small synthetic sample |
| Text completion Judge | Weak proof requests revision; detailed proof can pass the actual saved checklist; citizen confirmation closes the tested case | This does not establish reliability for all text evidence |
| Visual completion | Passing advisory result waits for Addressal approval; department self-approval returns 403; Addressal approval then citizen confirmation closes the case | Controlled Judge verdict in this cloud acceptance case; visual-model limitations remain in the live-model report |
| Missed deadline | Duty Officer → Supervisor → Senior Officer → Addressal intervention, preserving the existing work portal | Timers advanced in the isolated fixture; no actual citizen deadline changed |
| Published notice, direct answer | Department uploads an approved synthetic Mahur water schedule through the API; upload retry deduplicates; real Agent 1 uses the notice; zero repair orders; citizen confirms | Uses a registered synthetic authority/source fixture, not an assertion about an actual government circular |
| Unrelated continuing outage | A Kinwat outage does not close from the Mahur notice; the local policy requires human review, so it does not incorrectly invoke the automated planner lane | Correct human routing is the expected outcome here |
| Unsafe input | Prompt-injection complaint remains citizen input and does not gain administrative authority | A scenario check, not a complete security penetration test |
| Officer portal names | All 28 departments have Duty Officer, Supervisor and Senior Officer choices; no old Department Officer role labels on the checked account page; no mobile overflow | Browser checks cover the selected flows, not every screen size |

The deterministic cloud acceptance run passed its full workflow checks across
100 API requests. Its controlled agent responses test integration and guards;
they are **not real LLM calls**. Separate real-model runs exercised intake,
Agent 1, Judge and the published-notice case.

The expanded local Python regression run passed **1,042 tests**, with **42
environment-dependent tests skipped**. Skips are not passes. Earlier role/UI
verification and the new public browser checks are recorded in
[the officer verification report](OFFICER_ROLE_LABEL_VERIFICATION.md).

## What happened to the actual open grievances?

| Read-only audit | Result | Meaning / next action |
| --- | --- | --- |
| Open, nonhistorical grievances | 60 | Every one was checked against active V4 |
| Policy-version, department, deadline, privacy or required-review mismatches | 0 | Stored live decisions matched the current evaluator for the checked inputs |
| Cases needing at least one policy answer | 60 | Ask the citizen for the missing current information; do not guess answers |
| Cases with service deadlines already past | 28 | Officers need to work the overdue queue; correct policy calculation does not mean the service was delivered |
| Valid department/level owner mappings | 84 | 28 departments × Duty Officer, Supervisor and Senior Officer |
| Recorded escalation levels | 32 Duty, 28 Supervisor | Current snapshot; not a promise that every overdue case should have the same level |
| Older SLA signals awaiting delivery | 29 department reminders + 6 central escalation signals | These legacy event types have no matching consumer in the checked outbox dispatcher; delivery remains an operational gap |
| Other pending event | 1 citizen-email event | Pending does not establish that an email was delivered |

The newer escalation notification path and in-portal escalation information
were tested separately. Their success must not be used to claim that the 35
older SLA events were delivered. Those events were not silently marked sent.

For the replay, the test copied category, location identifiers, original
submission time and routing-relevant flags into fresh synthetic records. It
did **not** copy complaint text, identities, addresses or real policy-answer
values. Four initial replay department differences were caused by omitted
routing context in the test copies. Preserving that context removed the
differences: final V4 department, deadline and original submission time matched
for **all 60 copies**. The live database itself was not changed to obtain this
result. This replay validates structural routing/deadline behavior, not the
citizens' narrative accuracy or the handling of every possible answer value.

## Measured timings and availability

| Measurement | Observed result | Interpretation |
| --- | --- | --- |
| Active-policy database read | About 0.66–0.72 ms, five reads | Database query time; excludes a public request and agent work |
| Cloud activation, small workflow fixture | V2 147.89 ms; V3 175.78 ms; V4 174.85 ms | Activation API response includes synchronous fixture recalculation |
| Cloud activation, 60 redacted open-case copies | V2 841.58 ms; V3 818.91 ms; V4 858.66 ms | Each activation processed all 60; final V4 comparison had zero differences |
| Deterministic cloud workflow requests | 100 requests; maximum about 402 ms | No real model latency in this suite |
| Real intake model calls in the expanded run | Roughly 1.1–11.7 seconds per call | Multiple model turns can occur within one citizen turn |
| Final successful notice intake | About 1.71 s + 8.54 s + 1.56 s of model time | Around 11.8 seconds of model time before other processing; a successful reply can still be slow |
| Notice Agent 1 decision | About 1.73 s | Actual successful `resolve_with_official_notice` decision |
| Real repair planner | About 2.41 s | Actual model call in the expanded run |
| Real text Judge calls | About 1.09 s and 4.47 s | The tested revision/pass decisions |
| Repeat public availability sample | 30/30 requests passed across citizen, officer and category endpoints | Citizen median 569 ms; officer 587 ms; category 292 ms |

An earlier public sample had **one failed category request out of 90 requests**.
The cause was not established by that sample. The follow-up 30 requests all
passed. Therefore this report does **not** claim uninterrupted availability or
that cloud speed equals local speed. There was no test-triggered service
restart; that fact alone is not an uptime guarantee.

The first expanded real-model run also hit an approximately **8-second planner
timeout** during the notice scenario. Its job remained pending for retry,
without falsely resolving the case. Other notice attempts exposed a structured
model-output error, a conservative human handoff and sensitivity to the test
notice's search terms. The final bounded notice run passed after clarifying the
synthetic citizen question and using appropriate topic terms, while retaining
department, date and locality restrictions. Those changes improved the test
fixture; they do not prove the model can never time out or misunderstand a
notice. The full expanded batch was **not wholly green in one uninterrupted
real-model run**.

## How to make agents faster

| Priority | Current observation | Proposed change | How to accept it |
| --- | --- | --- | --- |
| 1 | Policy reads and calculations are already fast | Show deterministic missing-policy questions immediately; avoid asking an LLM to rediscover a known field definition | Same required answers, no bypasses, lower time to first useful question |
| 2 | Notice intake used several sequential model calls | Reduce unnecessary tool round trips; batch independent read tools where their inputs are already known | Compare total model calls and full citizen-turn p50/p95 without reducing correct routing |
| 3 | Measured intake prompts grew from about 12,400 to 16,500 characters | Send bounded relevant history and category-specific policy context; keep stable instruction prefixes eligible for provider caching | Lower input tokens and latency; preserve current snapshot, privacy and escalation rules |
| 4 | The 8-second planner budget can expire before a valid response | Choose timeouts from measured latency distributions; retain asynchronous retry and clear pending status | Provider slowness creates neither duplicate orders nor false closure; retries remain bounded |
| 5 | A citizen may wait for multiple tool/model steps | Use the existing stream for immediate progress and early useful text | Faster first visible response; separately measure final completion so streaming does not hide slowness |
| 6 | Transport and worker delay were not separately benchmarked | Measure queue wait, reuse HTTP connections, keep workers warm and inspect database-pool wait | Per-stage traces identify the actual bottleneck; no speculative claim of a 10× gain |
| 7 | A faster model might trade quality for latency | Benchmark an approved candidate on a labeled category/location/notice/evidence set before any provider change | Better p95 and cost with an agreed accuracy and safety threshold; no provider changed in this task |

Reducing three serial model calls to fewer calls is the strongest measured
opportunity. A deterministic policy update does not need an LLM: the uploaded
rules define category, jurisdiction, deadlines and required fields exactly.
The LLM remains responsible for understanding citizen language, planning work
and assessing submitted proof within those rules.

## Remaining work before a production launch

1. Implement and verify delivery/retry/monitoring for the legacy SLA event types;
   investigate the pending citizen-email event. Test actual configured delivery
   separately from in-app notifications, using authorized test recipients.
2. Complete missing-answer follow-up and officer handling of overdue actual
   cases. Do not rewrite case outcomes as part of acceptance testing.
3. Run a stable repeated real-model acceptance set with paraphrases, different
   languages, ambiguous locations, contradictory/expired notices and evidence
   negatives. Define expected labels and review disagreements. This small sample
   does not support a reliable percentage accuracy claim.
4. Add per-stage latency and error monitoring, then make and benchmark the speed
   improvements above. Include concurrent citizen conversations and uploads;
   the sampled reads and 60-case replay are not peak-load certification.
5. Establish a reviewed deployment/rollback procedure that supports the required
   availability target. The existing stop/start release procedure is unsuitable
   for promising zero downtime; it was not invoked during this test-only turn.
6. Close the previously recorded production infrastructure, credential/access,
   retention, recovery and operational-ownership gaps. The development RDS
   configuration and these checks alone do not establish government readiness.

## Reusable verification entry points

- `scripts/audit_cloud_policy_state.py`: read-only actual-case consistency audit.
- `scripts/benchmark_cloud_policy_updates.py --output <private-directory>`:
  redacted-case replay in a disposable schema; requires explicit remote
  acceptance opt-in. Reads citizen text only in memory to derive a misconduct
  flag, then discards it; does not copy or print the text.
- `scripts/verify_policy_workflows.py`: deterministic API/database workflow gate.
- `scripts/verify_live_workflows.py --remote-disposable-schema --output <private-directory>`:
  explicitly opted-in real-model scenarios; `--notice-only` selects the notice
  subset. Real-model calls are excluded from ordinary offline CI.

Use protected environment configuration for database and model credentials;
never paste them into commands, reports or commits. Test artifacts remain in
private, ignored directories. The scripts report checks and timings without
recording model reasoning or citizen text.

Related detail: [policy acceptance](POLICY_WORKFLOW_ACCEPTANCE.md),
[live-model limitations](LIVE_MODEL_WORKFLOW_VERIFICATION.md), and
[officer labels and Addressal approval](OFFICER_ROLE_LABEL_VERIFICATION.md).
