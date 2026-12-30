# Extension release verification

Scope: React citizen portal, React officer console, intake/resolver/reviewer agents,
shared API, workers, V1–V4 guidelines, recovery and task review. Native Flutter is
excluded from this release at the user’s explicit request.

| Layer | What is checked | Current evidence |
| --- | --- | --- |
| Functional | Intake, junk guards, consent, compatibility | 58 focused checks passed before changes |
| Unit | Contracts, policy evaluator, planner/reviewer safeguards | 325 focused checks passed before changes; final suite repeated after edits |
| Integration | Real PostgreSQL activation, privacy, timers, recovery, task ownership | 1,008 passed, 54 environment-dependent skips; includes email and Telegram helpers |
| System | Existing manual and agent-assisted officer workflows over local HTTP | 5 manual + 6 agent workflow checks passed; 25 official-notice checks passed separately |
| Acceptance | React citizen and officer browser flows, response-loss recovery | 34 browser acceptance tests passed |
| Independent policy comparison | 8,000 supplied cases per V2/V3/V4 | 24,000 compared, zero mismatches, no invalid inputs |
| Live models | Small synthetic intake, injection, resolver and reviewer behavior checks | 5 passed again on the deployed configured provider; no grievance writes or plan execution |
| Deployment | Exact commit, additive migrations, matching runtime flags and live health | Release c59aab1 deployed with V4; migration replay, live policy APIs and running planner/reviewer verified; React assets published |

The 24,000 comparison is deterministic policy validation, not LLM accuracy.
Live model behavior is reported separately. Five synthetic checks are a smoke
sample, not a claim of perfect answers. Unclear evidence and unsupported actions
must still go to human review.

The intake agent now receives active policy/version and effective local routing
in its state. Fresh tool catalogs include all categories in the selected version.
The resolver receives the effective executing departments, including exact local
overrides, rather than only category-master defaults. Execution and reviewer
write transactions remain fenced against policy changes.

Recovery stores only capability hashes on the server. The React confirmation
queue contains draft/operation identifiers and private capabilities, never
complaint text, addresses or map suggestions. It is created only after explicit
confirmation. Ordinary classified drafts can resume after browser restart;
protected draft text stays off persistent device storage. A pending first-start
operation contains only its message identifier/access capability, allowing a
saved server draft to be recovered after response loss without persisting text.
If a message never reached the server, the citizen must send it again; the UI
must not claim it was saved or submitted.

In-app missing-reply reminders are unique per saved stage/activity. Silence does
not file or close a complaint. Task transfers retain a stable task identity,
move only unfinished work, preserve independent tasks, rewire dependencies and
stop unchanged ownership loops for senior review. Cropped/resized/unclear photos
produce conservative review findings, not fraud accusations. Recurrence uses
cited distinct older incidents at the same recorded locality; uncertainty remains
visible and no root cause is asserted from counts alone.

New React screens use readable forms, consistent spacing, responsive tables,
clear dates, ordinary-language outcomes and explicit review before activation.
Policy upload accepts the four configuration CSV files for V2/V3/V4. Version
activation remains forward-only; arbitrary new versions/backward switching are
not introduced. Existing notices, Telegram, Vapi and email components are retained.

Production release must not run the old unconditional seed or overwrite an active
catalog. Apply additive migrations, test the built image, use one matched version
across API/workers and verify actual live health and browser assets. Runtime
secrets stay on the server; no secret values belong in this report.

## Deployment record and practical readiness

Backend release: `c59aab1e4ac4c73dcfbfeaeb7724dbaa318a25ad` on `phase5ui`.
The subsequent documentation commit records results; it does not change runtime code.
Citizen portal: https://dq8boqvd8dkmu.cloudfront.net/
Officer console: https://d397u3xd8kh7nq.cloudfront.net/
The production database remains on V4. Replay applied no extra policy transitions.
Both published React entry files match their built asset names and render without page errors.
Internal authenticated read checks passed for current policy, history, ownership, inbox and delivery status.
Planner and reviewer containers are running. This is a smoke check, not sustained workload proof.

| Question | Honest answer | Next verification |
| --- | --- | --- |
| Are the supported policies dynamic? | Yes: selected validated V2/V3/V4 snapshots drive rules and effective department routing. Activation is forward-only. | Observe representative officer cases in each supported policy in an isolated environment. |
| Are agents perfect? | No. Deterministic rules, constrained tools and human review reduce errors; five live-model examples do not establish general answer accuracy. | Evaluate a larger labelled multilingual sample, including ambiguous and unsafe inputs. |
| Is government production readiness established? | No. Deployment and automated tests establish narrower technical evidence. | Run an agency-reviewed pilot and record acceptance criteria before wider rollout. |
| What operations still need proof? | Real staff ownership, end-to-end notification expectations and operational recovery have not all been established by this release. | Verify real account permissions, staff coverage, backup restoration, rollback procedure, monitoring and realistic concurrent load. |
| What user experience needs field testing? | Responsive React acceptance checks passed; real citizen usability and language quality remain separate work. | Trial with officers and citizens, including accessibility and Marathi/Hindi interactions. |

No numerical government-readiness percentage or perfect-agent claim is implied.
