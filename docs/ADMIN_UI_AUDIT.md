# Admin console UI audit

The console now uses one green accent, a neutral background, flat bordered
surfaces and consistent controls. The redesign preserves the existing roles,
case actions, permissions, policy imports and agent workflows.

## Changes

| Area | Before | Updated |
| --- | --- | --- |
| Addressal/department navigation | Some links outside the menu; inconsistent icons; large mobile navigation always visible | Work and Manage groups; an icon for every route; a compact mobile toggle; account actions grouped separately |
| Mobile hierarchy | Navigation occupied most of the first screen | The current role and page title are visible before opening navigation |
| Page hierarchy | Competing headers, taglines and repeated tinted cards | A 26px desktop/24px mobile title, quieter section headings, shorter copy and more deliberate spacing |
| Metrics | Repeated elevated cards and multiple status accents | Bordered metric strips; one green accent; text and icons retain meaning without depending on color |
| Controls | Different button heights, radii, chip colors and spacing | Shared controls and focus treatment; no more than one enabled primary action on each audited initial screen |
| Official notice forms | Inline forms inherited modal height/overflow rules and could clip Publish | Inline forms flow with the page; Publish remains reachable on desktop and mobile |
| Settings | A grid of colorful information cards | A simple labeled information list |
| Dialogs | Layered blur/shadow containers | Native dialogs with focused entry, Escape handling, a clear close control and bounded scrolling |
| Loading/error states | Current guidelines could briefly look like V1; missing deliveries could imply success | Explicit loading and retry; unavailable delivery state stays unavailable |
| Reference labels | Taluka identifiers appeared when the reference request had not loaded | Stable bundled taluka labels remain available until server reference data arrives |

## Coverage and evidence

`scripts/audit_admin_ui.py` creates a disposable PostgreSQL schema and real local
API, activates fixture V4, files a synthetic case and creates a department work
order. It then captures the actual React pages using real API-issued sessions.
No live citizen data, live policy switch, external model or message delivery is
used by this audit.

The route matrix includes:

- Accounts, public AI logs and public workflow graph.
- All six Addressal queues, incident detail, policies, follow-up and notices.
- Duty Officer work orders, reopened disputes, deadlines, follow-up, notices and
  work-order detail; Supervisor and Senior Officer work/follow-up views.
- Super Admin analytics, incidents, grievances, grievance detail, case history,
  activity, follow-up, policies and settings.

Every route is captured at **1440px and 390px**: 64 route/role/viewport checks.
Additional images cover expanded mobile navigation and both native edit/action
dialogs, for **74 after images**. Raw screenshots and machine-readable results
are in ignored `.local/admin-ui-audit/before` and `.local/admin-ui-audit/after`.
The disposable schema and servers are removed afterward.

The verifier checks one page heading, nonblank rendering, no browser runtime
errors, no page-width overflow and at most one enabled primary action on each
captured initial screen. It also checks actual dialog focus and Escape closure.
These checks cover the specified widths and seeded states; they do not prove
that every possible user string, browser zoom or conditional state can never
overlap. Large evidence images retain their functional preview treatment.

Focused browser tests cover loading → error → retry, empty queues, mobile
navigation closure, icon links and notice-action reachability. The full browser
suite and API/database regression results are recorded after the final run.

## Re-run

```sh
.venv/bin/python scripts/audit_admin_ui.py \
  --database-url postgresql://<fixture-user>@127.0.0.1:<port>/nivaran_policy_test \
  --output .local/admin-ui-audit --label after
```

The command accepts only the isolated loopback fixture database through
`LocalWorkflowLab`. Keep generated session data and screenshots out of commits.
No credentials are printed by the runner.

Final local results: **50 browser tests passed**; the expanded working-tree
Python suite passed **1,086 tests**, with **42 optional environment skips**.
Both the notice-form reachability and policy loading/error/retry tests passed at
the required sizes. The audit repeated against the final UI and found zero
page overflow, runtime errors, blank pages or multiple enabled primary actions
in its captured initial views. Both edit and work-order dialogs passed focus and
Escape checks. Production build passed; the existing large-bundle warning remains.

## Cloud findings and deployment

UI commit `fff0449` was pushed to `phase5ui` and published to the officer
CloudFront site. A browser loaded the new sign-in layout and public graph at
1440px and 390px without page errors or width overflow. This asset-only release
did not restart the API or workers.

The read-only live API probe covered 35 requests using existing account scopes:
31 returned 200. Four notices requests (Addressal plus the three department
levels) returned the configured 404, `Official notices are disabled`. The other
queues, analytics, policies, escalation inboxes and delivery-status reads
succeeded. The interface now shows an explicit disabled state and no publish
controls for that configuration, with a focused regression test. It does not
pretend the feature is enabled or silently change the live automation flag.
The database has two active stored notices; enabling automated use of existing
notices remains an operational review/configuration step.

The deployment-state follow-up passed all seven focused layout/state tests,
including a disabled-notices response. This followed the full 50-test browser
run; it adds coverage for the new state without treating an unavailable backend
feature as successful notice publishing.
