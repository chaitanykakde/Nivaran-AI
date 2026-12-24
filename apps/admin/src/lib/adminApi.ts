// ===========================================================================
// adminApi — typed client for the Nivaran admin API.
//
// >>> REAL-BACKEND HOOK POINT <<<
// Every function below maps 1:1 to an endpoint in
// docs/ADMIN_DASHBOARD_ARCHITECTURE.md §5b. Today they resolve against the
// bundled SEED data so the console is fully interactive with NO backend.
//
// To go live:
//   1. Set VITE_USE_LIVE_API=true and VITE_API_BASE to your server-side proxy
//      (NOT the FastAPI backend directly). Never hardcode a raw IP; the UI
//      never displays the backend host.
//   2. The proxy injects `Authorization: Bearer <OFFICER_API_TOKEN>` server-side
//      (§3). The browser NEVER holds the officer token — do not add it here.
//   3. Each function already has the live `fetch(...)` call wired behind the
//      USE_LIVE flag; the seed branch is the fallback/demo path.
//
// Error contract (§5b "Common"): { "detail": "..." }; 401 missing token,
// 403 wrong token, 429 rate-limited (respect Retry-After), 503 RBAC unconfigured.
// ===========================================================================

import type {
  Grievance,
  GrievanceListFilters,
  GrievanceRow,
  Incident,
  Paginated,
  StatsResponse,
  CategoryMaster,
  DepartmentMaster,
  AuditEntry,
  Precedent,
} from './types'
import { loadSeedGrievances, loadSeedIncidents } from '../data/seed'
import { CATEGORIES, DEPARTMENTS, TALUKAS } from '../data/reference'
import { computeStats, paginate } from './query'

const USE_LIVE = import.meta.env.VITE_USE_LIVE_API === 'true'
// Backend base URL is fully env-driven (VITE_API_BASE); VITE_ADMIN_API_BASE is
// accepted as a legacy alias. The default points at a same-origin server proxy
// so no raw backend IP is ever hardcoded or shipped to the browser.
const BASE =
  (import.meta.env.VITE_API_BASE as string | undefined) ??
  (import.meta.env.VITE_ADMIN_API_BASE as string | undefined) ??
  '/api'

/**
 * Thin fetch wrapper for live mode. Calls go to the SERVER-SIDE PROXY, which
 * adds the officer bearer token — see §3/§7. This client holds no secrets.
 */
async function httpGet<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { Accept: 'application/json' },
    // credentials: 'include', // if the proxy uses a session cookie
  })
  if (res.status === 429) {
    const retry = res.headers.get('Retry-After')
    throw new ApiError(429, `Rate limited — retry shortly${retry ? ` (${retry}s)` : ''}.`)
  }
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { detail?: string }
    throw new ApiError(res.status, body.detail ?? res.statusText)
  }
  return (await res.json()) as T
}

async function httpSend<T>(method: 'POST' | 'PATCH', path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const b = (await res.json().catch(() => ({}))) as { detail?: string }
    throw new ApiError(res.status, b.detail ?? res.statusText)
  }
  return (await res.json()) as T
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

// ---- Seed snapshot (demo fallback) ----------------------------------------
const SEED_GRIEVANCES = loadSeedGrievances()
const SEED_INCIDENTS = loadSeedIncidents()

// ===========================================================================
// §5b.1  GET /api/admin/grievances — list/search (paginated)
// ===========================================================================
export async function listGrievances(
  filters: GrievanceListFilters,
): Promise<Paginated<GrievanceRow>> {
  if (USE_LIVE) {
    const qs = toQuery(filters as Record<string, unknown>)
    return httpGet<Paginated<GrievanceRow>>(`/admin/grievances${qs}`)
  }
  return paginate(SEED_GRIEVANCES, filters)
}

// ===========================================================================
// §5b.2  GET /api/admin/grievances/{grv} — full case detail
// ===========================================================================
export async function getGrievance(grv: string): Promise<Grievance | null> {
  if (USE_LIVE) return httpGet<Grievance>(`/admin/grievances/${grv}`)
  return SEED_GRIEVANCES.find((g) => g.grievance_id === grv) ?? null
}

// ===========================================================================
// §5b.3  GET /api/admin/grievances/{grv}/audit — audit trail (newest first)
// ===========================================================================
export async function getAudit(grv: string): Promise<{ items: AuditEntry[] }> {
  if (USE_LIVE) return httpGet<{ items: AuditEntry[] }>(`/admin/grievances/${grv}/audit`)
  const g = SEED_GRIEVANCES.find((x) => x.grievance_id === grv)
  return { items: g?.audit ?? [] }
}

// ===========================================================================
// §5b.8  GET /api/admin/grievances/{grv}/precedents — RAG top-k similar cases
// ===========================================================================
export async function getPrecedents(grv: string): Promise<{ items: Precedent[] }> {
  if (USE_LIVE) return httpGet<{ items: Precedent[] }>(`/admin/grievances/${grv}/precedents`)
  const g = SEED_GRIEVANCES.find((x) => x.grievance_id === grv)
  return { items: g?.precedents ?? [] }
}

// ===========================================================================
// §5b.4–5b.7  Mutations (PATCH / assign / resolve / close / reopen)
// In the live build these POST/PATCH to the proxy; the demo mutates local
// state via src/lib/store.tsx, so these stubs document the shapes only.
// ===========================================================================
export async function assignGrievance(
  grv: string,
  body: { assigned_officer: string; department_id?: string },
): Promise<Grievance> {
  // POST /api/admin/grievances/{grv}/assign
  return httpSend<Grievance>('POST', `/admin/grievances/${grv}/assign`, body)
}
export async function resolveGrievance(grv: string, body: { resolution_text: string }): Promise<Grievance> {
  // POST /api/admin/grievances/{grv}/resolve
  return httpSend<Grievance>('POST', `/admin/grievances/${grv}/resolve`, body)
}
export async function closeGrievance(grv: string): Promise<Grievance> {
  // POST /api/admin/grievances/{grv}/close
  return httpSend<Grievance>('POST', `/admin/grievances/${grv}/close`, {})
}
export async function reopenGrievance(grv: string): Promise<Grievance> {
  // POST /api/admin/grievances/{grv}/reopen  (already exists on the backend)
  return httpSend<Grievance>('POST', `/admin/grievances/${grv}/reopen`, {})
}
export async function patchGrievance(
  grv: string,
  body: Partial<Pick<Grievance, 'status' | 'priority' | 'assigned_officer' | 'resolution_text'>>,
): Promise<Grievance> {
  // PATCH /api/admin/grievances/{grv}
  return httpSend<Grievance>('PATCH', `/admin/grievances/${grv}`, body)
}

// ===========================================================================
// §5b.9  GET /api/admin/incidents (/{inc})
// ===========================================================================
export async function listIncidents(): Promise<{ items: Incident[]; total: number }> {
  if (USE_LIVE) return httpGet<{ items: Incident[]; total: number }>(`/admin/incidents`)
  return { items: SEED_INCIDENTS, total: SEED_INCIDENTS.length }
}
export async function getIncident(inc: string): Promise<Incident | null> {
  if (USE_LIVE) return httpGet<Incident>(`/admin/incidents/${inc}`)
  return SEED_INCIDENTS.find((i) => i.incident_id === inc) ?? null
}

// ===========================================================================
// §5b.10  GET /api/admin/stats — dashboard metrics
// ===========================================================================
export async function getStats(): Promise<StatsResponse> {
  if (USE_LIVE) return httpGet<StatsResponse>(`/admin/stats`)
  return computeStats(SEED_GRIEVANCES, SEED_INCIDENTS.length)
}

// ===========================================================================
// §5b.11  Reference data (cacheable) — categories / departments / talukas
// ===========================================================================
export async function getCategories(): Promise<CategoryMaster[]> {
  if (USE_LIVE) return httpGet<CategoryMaster[]>(`/admin/categories`)
  return CATEGORIES
}
export async function getDepartments(): Promise<DepartmentMaster[]> {
  if (USE_LIVE) return httpGet<DepartmentMaster[]>(`/admin/departments`)
  return DEPARTMENTS
}
export async function getTalukas(): Promise<string[]> {
  if (USE_LIVE) return httpGet<string[]>(`/admin/talukas`)
  return TALUKAS
}

// ---- helpers ---------------------------------------------------------------
function toQuery(params: Record<string, unknown>): string {
  const sp = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '') continue
    sp.set(k, String(v))
  }
  const s = sp.toString()
  return s ? `?${s}` : ''
}

/** True when running on bundled seed data (shown in the "Demo data" banner). */
export const IS_DEMO = !USE_LIVE
