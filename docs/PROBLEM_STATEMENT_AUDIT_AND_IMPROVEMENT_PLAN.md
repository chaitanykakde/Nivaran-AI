# Nivaran AI — Problem Statement Audit & Improvement Plan

**Audit Date:** 2026-12-26 (status updated the same day after implementation)  
**Reference Specifications:**
- *HackFusion 4.0 — Participant Dataset Usage Guide: Agentic AI for Intelligent Grievance Redressal* (`packages/seed-data/csv/HackFusion_Dataset_Guide (3).pdf`)
- *Nivaran AI Part 1 System Design & Schemas* (`docs/architecture/part1-overview.md`)
- *Component 2 & 3 Production Architecture* (`docs/architecture/component_2_3_production_architecture.md`)

**Live Production Endpoints Verified:**
- Citizen Intake & Tracking Web (Flutter): `https://dq8boqvd8dkmu.cloudfront.net/`
- Officer Flutter Web: `https://dq8boqvd8dkmu.cloudfront.net/officer-app/`
- Admin / Officer Operations Console (React): `https://d397u3xd8kh7nq.cloudfront.net/`
- Backend API & 7 Workers (EC2 + RDS PG16/pgvector + S3 + SQS): `i-055611921a41c2d79` (`ap-south-1`)

---

## 1. Requirement-by-Requirement Audit Against the Problem Statement

| # | Problem Statement Requirement | Status | Live Evidence / Implementation |
|---|---|---|---|
| 1 | **Ingest all 3 CSV datasets** (30 categories, 800 history, 20 departments) preserving canonical IDs & joins | **Complete** | Seeded in RDS Postgres (`grievance_category_master`, `grievances` historical rows, `department_directory`, `taluka_master`) via `packages/seed-data/`. |
| 2 | **Accept Marathi, Hindi, English text/voice complaints** → structured draft + missing details + citizen confirmation before submission | **Complete** | `apps/mobile` (Flutter Web/App) + Deepgram client-side STT proxy (zero raw audio stored) + `services/api/domain/goal_agent.py`. Verified vague (`NEEDS_INFO`), out-of-scope (`OUT_OF_SCOPE`), and Marathi (`mr`) live on CloudFront. |
| 3 | **Policy checks driven by Category Master** (`sensitive`, `identity_hiding`, `auto_resolution_allowed`) — never hard-coded separately; sensitive never auto-closed | **Complete** | `nivaran_catalog.locks.is_policy_locked` + `ResolutionSolver.check_policy` & `close_ticket` hard-guard. Verified live on `C017` (`GRV-2026-000261`): `PRIVATE_ISOLATED`, `HUMAN_QUEUE`, `POLICY_LOCK_SENSITIVE`, `MASKED_RELAY` + `ANON-xxx`. |
| 4 | **RAG retrieval of top-k similar historical cases** as supporting evidence only (never overrides policy) | **Complete** | `services/enrichment-worker/tiered_rag.py` (`pgvector` cosine top-5, taluka-first with district fallback, self-match excluded, deduplicated). Displayed with `% match` in Admin & Officer UI. |
| 5 | **Duplicate & `#INC` incident grouping** (semantic + broad location + time window) while preserving every individual `#GRV` ID | **Complete** | `services/enrichment-worker/incident_cluster.py` with landmark-conflict protection (`places_conflict`) and separate `CANDIDATE_RELATED` links. Every `#GRV` retains its own status & audit trail. |
| 6 | **Route case & execute mock department work orders** (AI Lane Autonomous Agent + Human Queue) | **Complete** | `services/routing-worker` routes to `AI_LANE` vs `HUMAN_QUEUE` (one-way escalation never downgraded). `packages/resolution/nivaran_resolution/agent.py` (`AutonomousResolutionAgent`) runs 8 tools (playbook, RAG, cluster surge, work order, `DEPT_DISPATCH` outbox, citizen notify, human escalation) via DeepSeek/Gemini + deterministic fallback. |
| 7 | **Monitor SLA & escalation** using `sla_days` and `submission_date` | **Complete** | `nivaran-sla` sets due dates and moves overdue cases to `HUMAN_QUEUE` with reason `SLA_BREACH`. The first version of this audit claimed this before it was true: breaches were only flagged. Escalation was added afterwards and verified live on `GRV-2026-000275`. |
| 8 | **Full citizen ↔ department resolution, reopen, and 2× dispute S3 proof-photo loop** | **Complete** | Citizens see department action & S3 completion proof photos in Track Status (`apps/mobile`). 1st "No" (`DISPUTE`) reopens to `HUMAN_QUEUE` (`dispute_count=1`, photo upload still hidden/`409`). 2nd "No" (`dispute_count=2`) unlocks S3 proof-photo upload in Admin (`POST /api/officer/grievances/{id}/resolution-proof`) and blocks resolving until proof photo is uploaded. Verified live on `GRV-2026-000266` through final `CONFIRM` → `CLOSED`. |
| 9 | **Role-based Admin/Officer Console + Photo Forwarding** | **Complete** | Scoped JWT RBAC (`officer.d001`..`d020`, read-only `superadmin`), sensitive photo RBAC (`401`/`403`/`200`), AI vs Human lane filters, Forward-to-Department (`reroute-department`), dual Citizen vs Department Proof photo galleries. |
| 10 | **Complete Audit Trail** (actor, timestamp, agent/model, confidence, tool/action, policy rule, decision summary) | **Complete in product** / **external trace link not live** | Stored in `audit_logs`; shown per case, on the Activity page (all cases in the officer's scope) and as a CSV export. Tracing code is in place but `LANGFUSE_ENABLED=0`: a Langfuse account and keys are needed. |
| 11 | **Neural multilingual embeddings for RAG & clustering** | **Complete** | All 1,066 records use `gemini-embedding-001-v1`. The first version of this audit said `hash-v1`; that was wrong. Hindi and English reports of the same leak join one `#INC` live. |
| 12 | **Sentiment indicator + Demo-SLA disclaimer in Admin UI** | **Complete** | Triage card on the case page shows summary, sentiment, confidence and policy reason; SLA badges are labelled "Demo SLA". |
| 13 | **Production government hardening** | **Partial** | Done: officer live updates (SSE), photo metadata stripping, scoped audit export, automated tests in CI. Not done: see section 3. |

---

## 2. Plan Status

| # | Item | Status |
|---|---|---|
| 1 | Langfuse trace link | Code done. Needs an account and keys to switch on. |
| 2 | Sentiment, triage card, Demo SLA label | Done |
| 3 | Neural embeddings | Done (was already live) |
| 4 | `LOW_CONFIDENCE` not inherited by cluster siblings | Done |
| 5a | Live officer updates (SSE) | Done, verified in the browser |
| 5b | Real SMS / WhatsApp / email to citizens | Not done. Messages are recorded as `SANDBOXED`; needs provider accounts. |
| 6a | Photo metadata (EXIF/GPS) stripping | Done |
| 6b | S3 pre-signed direct upload | Not recommended: it would store photos before their location data is removed. |
| 7a | Audit export (CSV) | Done. PDF not done. |
| 7b | Government SSO, MFA | Not done. Needs an identity provider. |
| 8 | KMS identity vault, load balancer, multi-server | Not done. Adds AWS cost. |
| 9 | Automated regression gate | Partly done. CI now runs the backend tests, admin build and Flutter tests. A nightly scored run against live models is not done. |

### Also fixed while testing
- Citizen photos on ordinary cases opened without a login.
- Bribery reports went to the accused department. They now go to `D020` with the identity hidden (a policy choice: the 30 official categories have none for this).
- The citizen's named taluka now wins over the model's guess; places match across Devanagari and Latin spellings.
- A read-only database setting could leak between pooled connections and stop the workers from writing.
- The Activity page only listed the current browser session. It now shows the stored audit trail.
- Returning visitors saw blank icons after a release, because old fonts were cached for a year. Each release now has its own asset path.
- The officer app showed UTC deadlines without saying so (5.5 hours off), and put the officer token in photo URLs.

## 3. Remaining Gaps, in Priority Order

1. **Sign-in is not government-grade.** The admin site signs in automatically as `officer.d002`, and all seeded accounts share one demo password. Turn this off before real citizen data is used, then add SSO and MFA.
2. **Citizens receive no real messages.** Status is visible only by tracking the case.
3. **Single server.** One EC2 instance runs the API and all workers; there is no failover.
4. **No encrypted identity vault (KMS)** for masked citizens.
5. **External trace link** is off until Langfuse keys are supplied.
6. **No scored evaluation** (RAG precision, `#INC` F1). Tests check fixed scenarios only.
7. **Voice intake** was not re-tested in this round.
