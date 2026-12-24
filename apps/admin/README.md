# Nivaran AI — Officer Console (`apps/admin`)

A polished, professional **officer/admin dashboard** for triaging and managing
civic grievances end-to-end: list/search, case detail with full history, officer
actions (assign / resolve / reopen / close / change priority), incident clusters,
RAG precedents, and live dashboard stats.

> **This build runs entirely on bundled SEED data** (`src/data/`) so it is fully
> interactive for a hackathon demo with **no backend required**. Every action
> updates local state and appends an audit entry, so the console "feels live"
> ("human-look actions"). The real admin APIs do not exist yet — they are fully
> specified in [`docs/ADMIN_DASHBOARD_ARCHITECTURE.md`](../../docs/ADMIN_DASHBOARD_ARCHITECTURE.md)
> and wiring to them is a drop-in (see **Going live** below).

## Stack

- **Vite + React 18 + TypeScript**
- **Tailwind CSS** (class-based dark mode, light/dark toggle)
- **Recharts** for the trend / donut / breakdown charts
- **React Router** (SPA, no server)
- **lucide-react** icons
- Multilingual: **English / हिंदी / मराठी** (`src/i18n`)

## Run

```bash
cd apps/admin
npm install
npm run dev        # http://localhost:5173
# production build:
npm run build      # tsc -b && vite build  -> dist/
npm run preview    # serve the production build
```

`npm run build` is verified to pass (TypeScript strict + Vite production build).

## Screens

| Route | Screen | What it shows |
|---|---|---|
| `/` | **Dashboard** | Stat cards (open / in-review / resolved / disputed / human-review queue / SLA breaches), submissions-vs-resolutions trend, status donut, top-category and by-department charts, recent grievances. All computed from seed data. |
| `/grievances` | **Grievances list** | Server-feel paginated, sortable table with status/priority/human-review badges. Filters: status, category, department, taluka, priority, human-review toggle, free-text search (URL-synced). Row → detail. |
| `/grievances/:id` | **Case detail** | Header + badges, PII-scrubbed summary with masked identity, officer **action bar** (policy-gated), **audit timeline** (AI_SYSTEM + officer), **precedents** panel, incident link, SLA/meta. |
| `/incidents` | **Incidents** | `#INC` clusters (shared category + taluka) with member counts. |
| `/incidents/:id` | **Incident detail** | Member `#GRV` cases. |
| `/settings` | **Settings** | Phase-2 RBAC note; shows data-source mode and the server-side-token / policy-lock posture. No login (phase 1, by design). |

## How it is structured

```
src/
  data/
    reference.ts   # C001–C030 categories, D001–D020 departments, 16 talukas, officers
    seed.ts        # deterministic generator: ~52 grievances + audit + precedents + incidents
  lib/
    types.ts       # typed domain models mirroring the architecture doc §6 + enums.py
    adminApi.ts    # >>> typed API client; one fn per doc §5b endpoint <<<
    query.ts       # pure filter / sort / paginate / stats (what the backend will do)
    policy.ts      # policy-lock gating (sensitive → human review, no auto-close)
    store.tsx      # in-memory store + "live" actions (assign/resolve/reopen/close/priority)
    format.ts, theme.tsx
  i18n/
    dictionary.ts  # typed EN / HI / MR dictionaries + status/priority/privacy labels
    index.tsx      # I18nProvider + useI18n()
  components/ (Layout, FilterBar, badges, charts, StatCards, ActionBar,
               AuditTimeline, Precedents, common)
  pages/ (Dashboard, GrievancesList, CaseDetail, Incidents, IncidentDetail, Settings)
```

### Seed data
`src/data/seed.ts` uses a seeded PRNG (`mulberry32`) so the dataset is **identical
on every load** (stable demo/screenshots). Each grievance carries a realistic
PII-free `scrubbed_summary`, a small **audit trail** (AI commit → route → optional
human-review flag → officer actions, newest first) and 2–3 **precedents** with
similarity scores. Some grievances are clustered into `#INC` incidents by shared
category + taluka. All synthetic — no real citizens or identities.

### Action gating (policy locks)
`src/lib/policy.ts` encodes the spec's policy locks (architecture doc §6/§7):
categories that are **sensitive / identity-hiding / `auto_resolution_allowed=false`**
(`C010, C017, C018, C026, C030`) force **mandatory human review** — the UI shows a
lock banner, **auto-close is disabled**, and Resolve requires a mandatory note.
Sensitive cases render masked (`ANON-xxx`, lock icon, never a name).

### Multilingual
Topbar language switcher (EN / हि / मर) localizes **all UI chrome** — nav, page
titles, table headers, filter labels, stat-card titles, button labels, status /
priority / privacy badge labels, empty & loading states. Grievance **content**
stays as authored. Preference persists in `localStorage`.

## Going live (wiring the real admin APIs)

The whole data layer is behind `src/lib/adminApi.ts`, whose functions map 1:1 to
the endpoints in **`docs/ADMIN_DASHBOARD_ARCHITECTURE.md` §5b**
(`GET /api/admin/grievances`, `/{grv}`, `/{grv}/audit`, `/{grv}/precedents`,
`/stats`, `/incidents`, `/categories|departments|talukas`, and the
assign/resolve/close/reopen/PATCH mutations). Each already has the live `fetch`
call wired behind a flag.

```bash
# apps/admin/.env  (see .env.example)
VITE_USE_LIVE_API=true
VITE_API_BASE=/api        # your SERVER-SIDE PROXY base — env-driven, never a raw IP
```

**Security (architecture doc §3 / §7):** the officer **bearer token must never
live in the browser**. A Vite SPA cannot hold a server-only secret, so point
`VITE_API_BASE` at a thin **server-side proxy** (e.g. the Next.js app described in
the doc, or a small reverse proxy) that injects
`Authorization: Bearer <OFFICER_API_TOKEN>` server-side. This dashboard holds no
secrets and never displays the backend host. The proxy also handles 401/403/429/503
per the error contract (`adminApi.ts` surfaces `429` with `Retry-After`).

### Build queue note (for the backend agent)
The admin APIs this dashboard consumes are tracked in the architecture doc's
implementation queue (§9, tasks **B1–B9**) and the known gaps **G1–G4**
(persist `incident_id` / `assigned_officer` / `sla_due_at`; `PostgresRepository`
for list/stats; JWT RBAC; API TLS). The `adminApi.ts` function signatures are the
contract the frontend expects — implement the endpoints to those shapes and this
console wires up with only the two env vars above.
