# Testing report

Baseline pulled: `phase-2-test` fast-forwarded from e0b6b89 to f4241d5. Existing untracked iOS Flutter files were preserved. No git commit or push was made.

| Layer | Verification | Result |
|---|---|---|
| Python regression | Repository pytest suite, including backend/catalog/resolution and new MCP/email suites | 546 passed, 9 skipped in final run |
| Gemini adapter | Schema translation and trusted UI confirmation gate | Passed |
| Flutter | Widget/controller/model tests at mobile width and desktop navigation | 17 passed |
| Flutter analysis | Final analyzer run | No issues found |
| Flutter build | Release web build, existing CloudFront API origin | Passed |
| React admin | TypeScript + Vite production build | Passed; existing large-bundle warning |
| MCP SDK | Tool discovery, auth failure, request validation, backend failures/timeouts | Passed |
| Registration integration | Real FastAPI in-memory staging: account signup/login → complaint draft → confirm → actual returned GRV → owner status → second account denied | Passed; no production grievance created |
| OAuth unit/integration | Client registration, redirect policy, state/PKCE binding, encrypted grants, full HTTP sign-in/callback/PKCE exchange and replay refusal, code single-use, refresh rotation, scope escalation refusal, revocation | Passed |
| Live HTTPS | OAuth metadata and protected resource metadata | HTTP 200 |
| Live auth | Unauthenticated /mcp | HTTP 401 |
| Live tools | Eight tools discovered; department/location/unsupported-ward invocation | Passed |
| Live private-status guard | Service credential attempts status | Refused as expected |
| Live OAuth ingress | Dynamic client registration → PKCE authorization redirect → CSRF-protected consent form | HTTP 201 → 302 → 200 |
| PostgreSQL notification trigger | Transaction-local temporary staging tables: INSERT/status transition produce events; unchanged status/confidential case suppressed | Passed; production outbox untouched |
| Brevo provider | Credential validation, active sender inspection, clearly labeled delivery test to account owner | Provider accepted, returned message reference; inbox delivery not independently verified |
| Data reset | Before/after SQL counts, Redis flush, configured queue purges, S3 grievance-prefix deletion | Complete; details below |

## Fresh-start evidence

Removed: 1,082 grievances, 800 history rows, 665 drafts, 120 incidents, 14 incident links, 210 tasks, 282 receipts, 3,453 audit rows, 933 outbox events, 282 processed-message rows, and 10 attachment records. All allowlisted case tables verified zero after truncation. Eleven grievance attachment objects removed from the active media bucket; the older media bucket had none under that prefix. Four grievance queues/DLQs purged. Grievance Redis cleared and API/workers restarted.

Preserved: 30 categories, 20 departments, 16 talukas, playbooks and login accounts. SEED_INCLUDE_HISTORY=0 verified in the running API environment. Superadmin reads the same cleared case/audit tables. Historical CSV source fixtures remain in source control as project reference material; they are no longer seeded into the operational database.

Citizen web was published to the existing S3/CloudFront distribution with versioned assets and cache invalidation, preserving officer-app and APK paths. A new receipt data epoch removes stale v1 local receipts on app load.

## Honest limits

The public protocol and account consent page were verified directly. An actual ChatGPT custom-app connection and Gemini client connection have not been completed inside those products; workspace eligibility, human account consent and platform review remain separate acceptance steps. No provider API key was substituted for citizen identity.

Registration tests use an isolated in-memory staging backend. The live SQL trigger test used temporary tables rolled back at the end. Real department physical work, live voice hardware, multiserver failover, email inbox/bounce webhooks, and external consumer-app mobile availability were not certified. Existing skipped tests retain their environmental prerequisites.

Nine skipped repository tests are not counted as passed. See WORKFLOW_AUDIT.md for actor ownership and outstanding requirements.

## Final deployment notes

Desktop and 390px mobile browser review passed for the prominent sign-in panel, anonymous feedback and polished account form. Final source tests: 546 passed / 9 skipped. Unused Docker images were retained because automatic approval review rejected broad image pruning as a risk to rollback images; no data-reset step depends on pruning those images.
