# Automatic sources, public search and intake controls

The transport identifies itself. The citizen is asked where the **problem** is,
not where they are submitting the report.

| Entry point | Source stored | Default policy reply preference |
| --- | --- | --- |
| Citizen website | WEB | portal |
| Native application | APP | portal |
| WhatsApp adapter | WHATSAPP | portal |
| Email adapter | EMAIL | email when not protected; otherwise portal |
| Telegram adapter | TELEGRAM | portal |
| Municipal MCP tools | MCP | portal |
| Voice adapter code | VOICE | portal |

These are separate concepts. A source tag grants no identity, permission or
proof of authenticity. The V4 `channel` policy field means **preferred reply
channel**, with allowed values `portal`, `sms`, `email`; it is not the submission
source. Defaulting that preference does not establish that email, SMS or bot
notifications are configured or delivered. Explicit citizen preferences are
preserved. Protected email intake cannot use a default to bypass privacy guards.

The reply preference is shown as a compact summary with an optional Change
button. It does not remain a blocking source question. If a future policy does
not support an appropriate default, its actual required question remains valid.
The model receives the known source and is instructed not to ask for it.

## Public graph and log links

The citizen sidebar opens the public AI logs on the officer website. The public
workflow graph retains its published-case selector and also accepts typed
GRV/INC identifiers, normalizing case, whitespace and a leading #. Invalid IDs
are rejected locally; unpublished/private cases remain unavailable publicly.
Searching never publishes a case or bypasses private receipt/officer checks.

The graph now distinguishes policy checks, Agent 1, Duty Officer work, completion
Judge, conditional Addressal approval and citizen closure. Recorded official
notice answers can bypass field work. A separate guide explains the conditional
Duty → Supervisor → Senior → Addressal path. An unselected diagram describes
available paths rather than asserting that a particular case followed them.

## Intake styling

The draft editor's urgency selector now uses the same width, spacing, border,
focus styling and responsive grid as its other controls. Readable translated
labels retain the existing LOW/MEDIUM/HIGH/CRITICAL values. The policy field form
uses the same theme, disables controls while saving, and lets citizens change
an inferred reply preference explicitly.

## Safe activation

The backend contract and draft constraint must be expanded before adapters send
new source tags. The migration preserves existing drafts and tokens. Existing
WEB/APP/WHATSAPP clients remain valid. Adapter activation follows backend
verification; source-compatible workers must remain available while new-channel
events exist, including during rollback.

Email and Telegram credentials are not present in this workspace. Their request
mapping is tested offline and the backend accepts their source tags; end-to-end
external mailbox/bot delivery requires configured credentials and authorized test
accounts. No messages are sent to real recipients by acceptance fixtures.

The deployed voice bridge keeps call state in memory. Changing its source tag
requires draining or preserving active calls; a restart must not silently lose
those sessions. Source support in the backend alone is not a claim that every
external adapter has been restarted or activated.

See [current workflow](CURRENT_SYSTEM_WORKFLOW.md) and
[SLA/speed release](SLA_SPEED_RELEASE.md) for related behavior and verification.

## Verified cloud activation

Backend and all eight workers serve source-aware release `bca4ef0`. Its exact
image passed deterministic policy/source/SLA/workflow gates, and its full
real-model batch passed all scenarios with 20 successful provider calls. Actual
public WEB intake returned in about 4.57 seconds with C003 and reply=portal,
asking for recurring status rather than submission source. The updated deployed
MCP service reached the public API, saved MCP on a synthetic anonymous draft and
returned in about 3.03 seconds without filing it. CloudFront's MCP route now uses
the new adapter; unauthenticated /mcp returns 401 and OAuth discovery returns 200.
Interactive citizen OAuth login was not exercised by that service-level check.

Email/Telegram source files are installed at the running services' paths, but
the existing polling processes were not restarted during active sessions. The
new voice adapter candidate image was built without restarting the active
in-memory bridge. Those activation steps remain explicitly listed in
[remaining tasks](REMAINING_TASKS.md).

Final compact-interface pass: all 44 React browser tests passed again, and both
production builds passed. The duplicate top case picker was removed; the single
search includes published-case suggestions. The architecture guide is collapsed
by default. Landing filing actions are grouped and the intake welcome prompt is
subordinate to the page heading. The second public rollout sample recorded
449 successful requests out of 450 over about 1,087 seconds; one officer-site
connection attempt failed, followed by successful reads. No backend downtime
was observed by those samples, but uninterrupted availability is not proven.

Final published-interface verification: frontend commit `de38acd` was published
to both CloudFront sites; both distributions reported Deployed. A real browser
confirmed one graph search, no duplicate picker, a collapsed architecture guide,
mobile layout, grouped landing actions and the citizen public-log link. The
public API returned 200 and build `bca4ef03b302309bd25a38f3c29ce6d0cea045f1`.
UI-only commits do not require replacing the already verified backend image.
