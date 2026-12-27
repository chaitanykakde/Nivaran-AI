# Citizen-to-resolution workflow audit

This is a source/runtime audit and a regression record, not a claim that every possible application defect is known. Existing upstream improvements were pulled before these changes. Verification status belongs in TESTING_REPORT.md.

| Step | Responsible actor | Issue / evidence | Fix or required action | Status |
|---|---|---|---|---|
| First visit | Citizen / Flutter UI | Guest sign-in was a small side-row action | Prominent localized access panel first in welcome scroll; sign-in and anonymous actions | Implemented; widget tested |
| Navigation | Flutter UI | Desktop sidebar defaulted open | Modal drawer on demand at every intake width; dismiss before navigation | Implemented; desktop regression tested |
| Mobile access | Flutter UI | Initial access panel could sit under composer | Put access panel above hero and verify 390px interaction | Fixed after test caught it |
| Intake prompts | Citizen / UI | Limited feedback from small chips | Material ripple/focus interactions, 48px actions, clear anonymous guidance | Implemented; visual review still needed |
| Voice | Citizen / speech proxy | Auto-send and language errors are dangerous | Existing stop/review/edit-before-send flow retained; raw audio never stored | Existing tests pass; live mic device test pending |
| Location | Citizen / intake AI | Models can guess taluka or exact spot | Existing named-taluka and concrete-landmark rules remain authoritative | Existing location tests pass |
| Ward selection | Backend/catalog owner | No ward API or verified directory | MCP explicitly returns unsupported; provide a verified ward dataset/API before offering ward IDs | Open dependency |
| Photo collection | Citizen / attachment API | Arbitrary URLs risk SSRF and unstripped metadata | Keep existing multipart upload/metadata stripping; no MCP URL fetching | Existing tests pass; MCP media tools not implemented |
| Classification | Backend AI/catalog | External model may invent departments | MCP invokes backend analyzer and verifies category-to-department mapping against catalog | Implemented; API-mapping tests |
| Privacy | Backend policy gate | Sensitive reports must not enter ordinary handling | Preserve masked relay, independent routing and human locks; exclude sensitive email | Existing policy tests + email guards |
| Draft review | Citizen / AI client | A conversational request is not consent | Separate prepare/reply and create; show signed review before explicit yes | Implemented |
| Duplicate prevention | Backend transaction / MCP client | Retry after timeout can create extra reports | Stable actor-namespaced message UUID; confirm same draft; never automatic second registration | Implemented; backend atomic commit retained |
| One-time receipt recovery | Backend API owner | Start/confirm response lost after commit may not replay capability after restart | Report uncertainty honestly; add approved durable recovery flow before claiming perfect retries | Open backend limitation |
| Registration success | Backend | AI can claim success on failure | Return actual GRV/status only after accepted backend response; redact upstream errors | Implemented; failure tests |
| Receipt → status | Citizen / UI | Request reference did not itself act as navigation | Clickable receipt reference, existing primary Track button and recent-request cards | Implemented; widget tests |
| Status link in email | Citizen / Flutter | Email recipient needs the specific case opened | grievance_id deep link opens tracking automatically | Implemented |
| External identity | Citizen / MCP OAuth | No AI account bridge existed | SDK OAuth + PKCE and municipal login consent; encrypted session delegation; no model citizen IDs | Implemented; OAuth tests |
| Private MCP status | MCP security | Public backend status accepts guessed references | Verify account membership before read; service/anonymous status blocked | Implemented; isolation tests |
| Anonymous status in AI | Backend API owner | No read-only receipt-verification API | Keep blocked; do not use feedback as a credential probe | Open dependency |
| Submission processing | Enrichment worker / routing worker | Delayed queue/outbox delivery can stall routing | Existing submission relay and route-ready retry handling retained | Regression tests pass |
| Department routing | AI / officer | Low confidence, sensitive, multidepartment need humans | Preserve human queue and one-way escalation policy | Regression tests pass |
| Work orders | Department / officer | AI recommendation is not evidence that physical work happened | Existing task/inspection/completion workflow; officer and department remain responsible for field work | Demo integration; real municipal endpoints still required |
| Ongoing/status changes | All DB-writing actors | Some paths only wrote sandbox notifications | Transactional status trigger covers API, worker and officer changes uniformly | Implemented; live trigger test pending |
| Citizen email | Outbox worker / Brevo | Existing dispatcher marked sandbox notifications sent | Dedicated CITIZEN_EMAIL delivery path; provider acknowledgement, idempotency and retry/backoff | Implemented; tests pass |
| Email recipient | Citizen account / notifier | Unverified or model-chosen address could leak updates | Resolve current account from DB; require email proof; verification email + resend action | Implemented |
| Confidential reports | Privacy policy / notifier | Email could reveal protected case details | Skip anonymous, sensitive, identity-hiding cases; generic minimal content for ordinary cases | Implemented |
| Email delivery evidence | Brevo / operator | API acceptance is not inbox receipt | Audit accepted message ID; monitor failures; add delivery/bounce webhook reconciliation | Webhooks open |
| Resolution | Officer / citizen | Closing without citizen feedback bypasses accountability | Existing resolution → confirmation → confirm/dispute cycle retained | Existing regression tests |
| Dispute | Citizen / department | Repeated dispute requires stronger proof | Existing second-dispute S3 completion photo requirement retained | Existing proof/feedback tests |
| SLA | SLA worker / officer | Overdue cases need human action, not just labels | Existing SLA_BREACH human escalation retained | Regression tests pass |
| Fresh-start case counts | Database operator | 1,082 stored grievances were present | Explicit operational/history reset, including incident/task/audit/outbox data and grievance photos | Execution tracked in testing report |
| Superadmin data | Superadmin / database operator | Dashboard and activity would keep old records | Same case/history/audit reset; retain admin credentials and catalogs | Included in reset |
| Reseeding | Deploy operator | Deploy inserted historical grievances again | SEED_INCLUDE_HISTORY=0 persisted; seeder skips both history writes | Implemented |
| Stale browser receipts | Flutter storage | Local old receipts survive server cleanup | New data epoch; remove old v1 receipt cache when loaded | Implemented |
| Cache/queues | Operator / workers | Messages or in-process caches can recreate stale state | Stop writers, purge configured queues/DLQs, flush grievance Redis, restart | Reset runbook |
| Public MCP hosting | Operator / AWS | Saved SSH IP was obsolete and role lacked artifact permissions | SSM deployment; live CloudFront origin; approved narrow role grant | Deployment tracked separately |
| Availability | Infrastructure owner | Single t3.small with limited RAM | Isolated small containers; monitor memory; scale/failover needs budget and design | Remaining production hardening |
| Officer security | Identity owner | Demo/shared seeded passwords remain | Disable public demo access; provision distinct credentials, SSO/MFA | Existing risk; outside this patch |
| Provider distribution | Workspace admins / AI platforms | Hosted endpoint does not imply every ChatGPT/Gemini user can access it | Separate setup guides, account/workspace eligibility and publishing review | Documented; in-product tests pending |
