# Nivaran AI — Admin Dashboard: End-to-End Architecture & API Spec

A complete blueprint for the **officer/admin dashboard** that manages grievances:
list/search requests, view a case with its full history, take actions (assign,
resolve, reopen, close), see incident clusters and precedents, and read live stats.

**Audience:** the frontend dev building the dashboard + the backend agent building the
missing APIs. Read `docs/API_INTEGRATION.md` (citizen API) and `docs/PROJECT_STATUS.md` first.

> **Build the dashboard as a NEW app at `apps/admin/`** (Next.js). Do NOT modify
> `apps/web` (citizen PWA) or `apps/mobile`. Several admin APIs **do not exist yet** —
> they are fully specified in §5b and listed in the build queue in §9.

---

## 1. Goal & scope
- A clean, modern, professional dashboard to triage and manage grievances end-to-end.
- **No login/sign-up for now** (phase 1): the dashboard authenticates to the backend with a
  single server-side **officer token** (not exposed to the browser). A real JWT login is
  phase 2 (designed in §3, not implemented now).
- Must respect the backend's existing **safeguards** (officer bearer auth, rate limiting,
  input validation, policy locks, CORS). See §7.

## 2. System context
```
┌───────────────┐      HTTPS/HTTP            ┌──────────────────────────────┐
│  apps/admin   │  (server-side proxy)       │  FastAPI backend (EC2)        │
│  Next.js      │ ───────────────────────▶   │  services/api  :8000          │
│  (dashboard)  │   Authorization: Bearer     │  + intake-agent + workers     │
└───────────────┘   <OFFICER_API_TOKEN>      └───────────────┬──────────────┘
                                                             │
                                         RDS PostgreSQL ◀────┘   SQS ◀──┘ (worker: RAG/clustering/SLA)
```
- Backend base URL (dev): `http://43.205.217.182:8000` (public, CORS enabled, no TLS yet).
- All grievance data lives in **RDS** (grievances, audit_logs, grievance_history, category_master,
  department_directory, talukas). The admin APIs read/write there (requires `NIVARAN_DB_PERSIST=1`).

## 3. Auth model
### Phase 1 (now) — server-side officer token, no user login
- The browser **never** holds the officer token. The Next.js server (route handlers /
  server actions) holds `OFFICER_API_TOKEN` in a **server-only env var** and proxies admin
  calls, injecting `Authorization: Bearer <OFFICER_API_TOKEN>`.
- So the dashboard flow is: browser → `apps/admin` server route → FastAPI admin API.
- This keeps the token secret even without a login screen. Do **not** put it in `NEXT_PUBLIC_*`.

### Phase 2 (later, designed only) — department-email JWT RBAC
- Officer login (email/password or SSO) → backend issues a short-lived JWT with role +
  department claims → dashboard sends the JWT; backend `require_officer` validates it and
  scopes data to the officer's department. The current `guards/rbac.py` is the hook point.

## 4. Frontend architecture (`apps/admin`)
**Stack:** Next.js (App Router) + TypeScript + Tailwind CSS + shadcn/ui (Radix) +
TanStack Query (server state) + TanStack Table (data grid) + Recharts (charts) +
Zod (response validation). Clean, modern, accessible, light/dark.

**Structure:**
```
apps/admin/
  app/
    layout.tsx                 # shell: sidebar + topbar
    page.tsx                   # Dashboard (stats + recent)
    grievances/page.tsx        # list: table + filters + search + pagination
    grievances/[id]/page.tsx   # case detail: card, timeline/audit, actions, precedents
    incidents/page.tsx         # #INC clusters
    incidents/[id]/page.tsx    # incident members
    settings/page.tsx          # (phase 2) users/roles
    api/[...proxy]/route.ts    # server proxy that injects the officer token
  lib/api.ts                   # typed API client (calls the proxy)
  lib/types.ts                 # shared types (mirror §6)
  components/ (DataTable, FilterBar, StatusBadge, PriorityBadge, AuditTimeline,
               StatCards, TrendChart, CategoryBreakdown, ActionBar, DetailDrawer, EmptyState)
```
**Screens & UX:**
- **Dashboard:** stat cards (open / in-review / resolved / disputed, SLA breaches, human-review queue),
  a trend chart (submissions/resolutions over time), category + department breakdowns, recent grievances.
- **Grievances list:** server-side paginated table with columns `#GRV`, status badge, category,
  department, taluka, priority, `human_review` flag, submitted/updated. Filters: status, category,
  department, taluka, priority, human-review, date range, free-text search. Row click → detail.
- **Case detail:** header (`#GRV`, status, badges), the draft/grievance card (PII-scrubbed summary,
  category/department/urgency/privacy), **audit timeline** (AI_SYSTEM + officer actions), **precedents**
  (top-k similar historical cases), incident link, and an **action bar** (Assign, Resolve, Reopen, Close,
  change priority) — actions disabled per policy locks (e.g. sensitive/`auto_resolution_allowed=false`
  → "human review required", no auto-close).
- **Incidents:** list of `#INC` clusters with member count; detail shows member `#GRV`s.
- **Visual language:** status → colored badges (SUBMITTED=slate, IN_REVIEW=amber, RESOLVED=green,
  DISPUTED=red, CLOSED=gray); priority → LOW/MED/HIGH/CRITICAL scale; masked/sensitive → lock icon +
  `ANON-xxx`, never show identity.

---

## 5. Backend API catalog

### 5a. EXISTING endpoints (reference — already built; see API_INTEGRATION.md)
| Method | Path | Auth | Purpose |
|---|---|---|---|
| GET | `/health` | none | health |
| POST | `/api/intake/session/start` `/reply` `/edit` `/confirm` | stream_token | citizen intake (not for admin) |
| GET | `/api/grievances/{grv}` | none | public status |
| POST | `/api/grievances/{grv}/feedback` | receipt_token | citizen Confirm/Dispute |
| POST | `/api/intake/agent/analyze` | none | LLM preview |
| GET | `/api/admin/grievances/{grv}` | **officer** | single grievance triage view |
| POST | `/api/admin/grievances/{grv}/reopen` | **officer** | DISPUTED → IN_REVIEW |

### 5b. ADMIN endpoints to BUILD (full spec)
**Common:** base `…/api/admin/*`; header `Authorization: Bearer <OFFICER_API_TOKEN>`;
JSON; errors `{"detail": "..."}`; 401 missing token, 403 wrong token, 503 RBAC unconfigured.
**Pagination:** query `page` (1-based, default 1), `page_size` (default 20, max 100);
response `{ "items": [...], "page", "page_size", "total" }`.

#### 5b.1 `GET /api/admin/grievances` — **list/search (CRITICAL, missing)**
Query params (all optional): `status`, `category_id`, `department_id`, `taluka`, `priority`,
`human_review` (bool), `q` (free-text over scrubbed_summary), `date_from`, `date_to` (ISO date),
`sort` (e.g. `-submitted_at`), `page`, `page_size`.
Response `200`:
```jsonc
{ "items": [{
    "grievance_id":"GRV-2026-000004","status":"SUBMITTED","category_id":"C006",
    "category_label":"Drainage ...","department_id":"D003","priority":"HIGH",
    "broad_location_taluka":"Ardhapur","sensitive":false,"human_review":true,
    "incident_id":"INC-2026-000002","submitted_at":"...","updated_at":"..." }],
  "page":1,"page_size":20,"total":137 }
```

#### 5b.2 `GET /api/admin/grievances/{grv}` — **detail (exists; EXTEND)**
Extend the current response to the full case:
```jsonc
{ "grievance_id":"...","status":"...","category_id":"...","category_label":"...",
  "responsible_department_id":"...","broad_location_taluka":"...","broad_location_locality":null,
  "priority":"...","privacy_mode":"...","anon_relay_token":null,"sensitive":false,"identity_hiding":false,
  "scrubbed_summary":"...","assigned_officer":null,"sla_due_at":null,"resolved_at":null,
  "incident_id":"INC-...","langfuse_trace_url":null,"submitted_at":"...","updated_at":"..." }
```

#### 5b.3 `GET /api/admin/grievances/{grv}/audit` — **audit trail (missing)**
Returns the `audit_logs` rows (AI_SYSTEM + officer actions), newest first, PII-free:
```jsonc
{ "items":[{"actor":"AI_SYSTEM","action":"grievance.committed","model_meta":{...},
            "scrubbed_input":"...","created_at":"..."},
           {"actor":"officer","action":"grievance.reopened","created_at":"..."}] }
```

#### 5b.4 `PATCH /api/admin/grievances/{grv}` — **update (missing)**
Body (any subset): `{ "status":"IN_REVIEW|RESOLVED|CLOSED", "priority":"HIGH",
"assigned_officer":"officer@dept", "resolution_text":"..." }`. Returns the updated detail (5b.2).
**Rules:** reject auto-close / RESOLVED when the category has `auto_resolution_allowed=false` or
`human_review=true` unless a `resolution_text` + officer action is present (policy lock, §7).

#### 5b.5 `POST /api/admin/grievances/{grv}/assign` — **(missing)**
Body `{ "assigned_officer":"officer@dept", "department_id":"D003" }` → 200 updated detail.

#### 5b.6 `POST /api/admin/grievances/{grv}/resolve` — **(missing)**
Body `{ "resolution_text":"..." }` → sets `RESOLVED` + `resolved_at`; writes an AI_SYSTEM/officer audit row.

#### 5b.7 `POST /api/admin/grievances/{grv}/close` — **(missing)**
→ sets `CLOSED` (+ audit). `POST …/reopen` already exists (DISPUTED → IN_REVIEW).

#### 5b.8 `GET /api/admin/grievances/{grv}/precedents` — **(missing)**
RAG top-k similar historical cases (from the worker's pgvector lookup):
`{ "items":[{"grievance_id":"GRV-00401","similarity":0.56,"category":"...","taluka":"..."}] }`.

#### 5b.9 `GET /api/admin/incidents` and `GET /api/admin/incidents/{inc}` — **(missing)**
List `#INC` clusters `{ "items":[{"incident_id":"INC-2026-000002","size":3,"category_id":"C006",
"taluka":"Ardhapur","created_at":"..."}], "total":N }`; detail returns member `grievance_id`s.

#### 5b.10 `GET /api/admin/stats` — **dashboard metrics (missing)**
```jsonc
{ "by_status":{"SUBMITTED":40,"IN_REVIEW":12,"RESOLVED":80,"DISPUTED":3,"CLOSED":2},
  "by_category":[{"category_id":"C006","label":"...","count":21}],
  "by_department":[{"department_id":"D003","count":30}],
  "human_review_queue":9, "sla_breaches":4,
  "trend":[{"date":"2026-12-20","submitted":10,"resolved":7}],
  "totals":{"grievances":137,"incidents":21} }
```

#### 5b.11 Reference data (for filters/dropdowns) — **(missing, cacheable)**
`GET /api/admin/categories` → `[{category_id,category,subcategory,sensitive,identity_hiding,default_priority}]`
`GET /api/admin/departments` → `[{department_id,department_name,is_real_contact}]`
`GET /api/admin/talukas` → `["Ardhapur", ...]`

#### 5b.12 `GET /api/admin/queue` — **human-review work queue (optional)**
Filtered list where `human_review=true`, sorted by priority/age — same shape as 5b.1.

---

## 6. Data models & enums (source of truth: `packages/contracts`)
- **Grievance:** `grievance_id` (`GRV-YYYY-NNNNNN`), `status` (SUBMITTED|IN_REVIEW|RESOLVED|DISPUTED|CLOSED),
  `category_id` (C001–C030), `responsible_department_id` (D001–D020, D020 fallback), `priority`
  (LOW|MEDIUM|HIGH|CRITICAL), `privacy_mode` (ANONYMOUS|MASKED_RELAY|IDENTIFIED), `sensitive`,
  `identity_hiding`, `broad_location_taluka`, `scrubbed_summary`, `assigned_officer`, `sla_due_at`,
  `resolved_at`, `incident_id`, `submitted_at`, `updated_at`.
- **Incident:** `incident_id` (`INC-YYYY-NNNNNN`), members = grievance_ids.
- **Audit:** `actor` (AI_SYSTEM | officer), `action`, `model_meta` (JSON, PII-free), `scrubbed_input`, `created_at`.
- **Policy locks:** categories `C010,C017,C018,C026,C030` (+ any `sensitive`/`identity_hiding`/
  `auto_resolution_allowed=false`) ⇒ mandatory human review, never auto-close.

## 7. Conventions & safeguards the dashboard MUST honor
- **Auth:** admin endpoints need `Authorization: Bearer <OFFICER_API_TOKEN>` — injected server-side (§3).
  Never expose the token to the browser. 401/403/503 handling in the proxy.
- **Rate limiting:** backend limits per-IP (`RATE_LIMIT_PER_MIN`, default 60) → handle **429** (show
  "retry shortly", respect `Retry-After`). The dashboard's server proxy is one IP — keep polling modest
  (use TanStack Query caching; avoid tight intervals). Ask backend to raise the limit for the proxy IP if needed.
- **Input validation:** citizen text endpoints reject junk pre-LLM; admin writes should validate on the client too.
- **Policy locks:** gray out "Resolve/Close" when the case requires human review; the backend also enforces it.
- **PII:** only render `scrubbed_summary`; never request or show raw identity. Respect `privacy_mode`/`ANON-xxx`.
- **CORS:** enabled (`*` in dev; set `CORS_ALLOW_ORIGINS` to the dashboard origin in prod).
- **HTTP vs HTTPS:** backend is `http://` for now — the Next.js **server** proxy calls it (no browser
  mixed-content issue). For a production HTTPS dashboard this is the required pattern until the API gets TLS.

## 8. Configuration & key management
**`apps/admin` env (server-only unless prefixed `NEXT_PUBLIC_`):**
```bash
NIVARAN_API_BASE_URL=http://43.205.217.182:8000   # server-side
OFFICER_API_TOKEN=<officer token>                 # SERVER-ONLY secret (never NEXT_PUBLIC)
```
**Where the real keys live (for future rotation — do not duplicate into the dashboard):**
- Officer token: backend instance `/opt/nivaran/.env` (`OFFICER_API_TOKEN`). Rotate there + in the dashboard env.
- Gemini key, RDS DSN: backend `/opt/nivaran/.env` / AWS Secrets Manager (`nivaran-ai/dev/rds`).
- CI deploy: AWS access keys in **GitHub Secrets** (`AWS_ACCESS_KEY_ID/SECRET`); deploy via SSM on push to `backend`.
- Endpoint/base-URL changes: update `NIVARAN_API_BASE_URL` only; all calls read it from env.

## 9. Implementation queue (backlog — hand to the executing agent)
> If an item is missing a dependency, the agent should add it here and resolve it first.

### Backend (FastAPI) — build the missing admin APIs
| # | Task | Depends on | Notes/hints |
|---|---|---|---|
| B1 | `Repository.list_grievances(filters, page, page_size) -> (items,total)` + `PostgresRepository` impl | RDS, `NIVARAN_DB_PERSIST=1` | SQL `WHERE` from filters + `COUNT(*)`; index on status/category/department/submitted_at |
| B2 | `GET /api/admin/grievances` (5b.1) using B1 | B1, `require_officer` | pagination envelope; `q` → ILIKE on scrubbed_summary |
| B3 | Extend `GET /api/admin/grievances/{grv}` (5b.2) | PostgresRepository.get_grievance | add assigned_officer/sla/incident/precedent fields |
| B4 | `GET …/{grv}/audit` (5b.3) | `audit_logs` read method | newest first, PII-free |
| B5 | `PATCH …/{grv}` + assign/resolve/close (5b.4–5b.7) | repo update methods + policy gate | enforce policy locks; write officer audit rows |
| B6 | `GET …/{grv}/precedents` (5b.8) | worker `rag.retrieve_precedents` | reuse embeddings/pgvector (same provider as worker) |
| B7 | `GET /api/admin/incidents(/{inc})` (5b.9) | grievances.incident_id (ensure worker persists it) | **gap:** confirm worker writes incident_id to grievances; if not, add it |
| B8 | `GET /api/admin/stats` (5b.10) | aggregate SQL | cache ~30s |
| B9 | `GET /api/admin/categories|departments|talukas` (5b.11) | catalog/seed-data | can reuse CatalogProvider |
| B10 | Officer RBAC hardening + (phase 2) JWT | `guards/rbac.py` | keep shared-token for now; design JWT claims (role, department) |
| B11 | Rate-limit exemption/raise for the dashboard proxy IP | `guards/ratelimit.py` | env `RATE_LIMIT_PER_MIN` or per-path override |
| B12 | Tests for all new admin endpoints (offline + DB-gated) | — | mirror existing test style; keep suite green |

### Frontend (`apps/admin`, Next.js) — build the dashboard
| # | Task | Depends on |
|---|---|---|
| F1 | Scaffold Next.js + TS + Tailwind + shadcn/ui; app shell (sidebar/topbar) | — |
| F2 | Server proxy route + typed API client (injects officer token) | §3 |
| F3 | Grievances list (table, filters, search, pagination) | B2 |
| F4 | Case detail (card, audit timeline, precedents, action bar with policy-lock gating) | B3,B4,B5,B6 |
| F5 | Dashboard home (stat cards, trend + breakdown charts) | B8 |
| F6 | Incidents list + detail | B7 |
| F7 | Reference-data-driven filter dropdowns | B9 |
| F8 | Error/empty/loading states, 401/403/429 handling, light/dark | §7 |

### Known gaps to resolve (surface for the agent)
- **G1:** `grievances.incident_id` / `assigned_officer` / `sla_due_at` must be **persisted** by the
  worker/API (schema columns exist; confirm they're written) — needed by B3/B7.
- **G2:** The API's live repository must be **PostgresRepository** (`NIVARAN_DB_PERSIST=1`) for admin
  list/stats; the in-memory repo (tests) can't list.
- **G3:** Officer token is a shared dev token today → plan JWT (B10) before real multi-officer use.
- **G4:** No TLS on the API yet → dashboard must call it **server-side** (proxy); add API HTTPS for prod.

## 10. Milestones
1. **M1 (unblocks dashboard):** B1–B4, B9 + F1–F3 → list + detail + filters working.
2. **M2:** B5–B8 + F4–F6 → actions, precedents, incidents, stats.
3. **M3 (prod):** B10–B11, G1–G4 (RBAC/JWT, TLS, rate-limit, persistence) + F7–F8 polish.

---
*Related: `docs/API_INTEGRATION.md` (citizen API), `docs/PROJECT_STATUS.md` (system status),
`docs/IMPLEMENTATION.md` (backend run/test/deploy).*
