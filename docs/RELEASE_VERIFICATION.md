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
| Live models | Small synthetic intake, injection, resolver and reviewer behavior checks | 5 passed on configured provider; no grievance writes or plan execution |
| Deployment | Exact commit, additive migrations, matching runtime flags and live health | Backend V4 deployed; migration replay correction and React publication in progress |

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
