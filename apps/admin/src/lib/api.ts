// ===========================================================================
// api — typed client for the LIVE Nivaran officer backend.
//
// Every function maps 1:1 to an endpoint in services/api/routers/officer.py
// (prefix /api/officer) or services/api/routers/reference.py (/api/reference).
// Auth: an officer bearer token is sent on every /api/officer call.
// ===========================================================================

import { API_BASE } from './config'
import type {
  Analytics,
  CaseDetail,
  DirectGrievance,
  IncidentRow,
  LoginResponse,
  RefCategory,
  RefDepartment,
  RefTaluka,
} from './types'

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

/** True for auth failures that should bounce the user back to login. */
export function isAuthError(e: unknown): boolean {
  return e instanceof ApiError && (e.status === 401 || e.status === 403)
}

async function parseError(res: Response): Promise<never> {
  if (res.status === 429) {
    const retry = res.headers.get('Retry-After')
    throw new ApiError(429, `Rate limited — retry shortly${retry ? ` (${retry}s)` : ''}.`)
  }
  const body = (await res.json().catch(() => ({}))) as { detail?: unknown }
  const detail =
    typeof body.detail === 'string'
      ? body.detail
      : Array.isArray(body.detail)
        ? body.detail.map((d: { msg?: string }) => d?.msg).filter(Boolean).join('; ')
        : res.statusText
  throw new ApiError(res.status, detail || res.statusText)
}

function authHeaders(token: string): HeadersInit {
  return { Accept: 'application/json', Authorization: `Bearer ${token}` }
}

async function getJson<T>(path: string, token: string): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { headers: authHeaders(token) })
  if (!res.ok) await parseError(res)
  return (await res.json()) as T
}

async function postJson<T>(path: string, token: string, body?: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body ?? {}),
  })
  if (!res.ok) await parseError(res)
  return (await res.json()) as T
}

// ---- Auth ------------------------------------------------------------------

export async function login(username: string, password: string): Promise<LoginResponse> {
  const res = await fetch(`${API_BASE}/api/officer/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  if (!res.ok) await parseError(res)
  return (await res.json()) as LoginResponse
}

// ---- Officer queues --------------------------------------------------------

export function getIncidents(token: string): Promise<{ incidents: IncidentRow[] }> {
  return getJson('/api/officer/incidents', token)
}

export function getDirectGrievances(token: string): Promise<{ grievances: DirectGrievance[] }> {
  return getJson('/api/officer/direct-grievances', token)
}

export function getCaseDetail(id: string, token: string): Promise<CaseDetail> {
  return getJson(`/api/officer/grievances/${encodeURIComponent(id)}`, token)
}

export function getAnalytics(token: string): Promise<Analytics> {
  return getJson('/api/officer/analytics', token)
}

// ---- Officer mutations -----------------------------------------------------

export function resolveGrievance(
  id: string,
  resolution_text: string,
  token: string,
): Promise<{ grievance_id: string; status: string }> {
  return postJson(`/api/officer/grievances/${encodeURIComponent(id)}/resolve`, token, {
    resolution_text,
    grievance_ids: [],
  })
}

export function assignGrievance(
  id: string,
  officer_username: string | null,
  token: string,
): Promise<{ grievance_id: string; assigned_officer: string }> {
  return postJson(`/api/officer/grievances/${encodeURIComponent(id)}/assign`, token, {
    officer_username,
  })
}

export function reopenGrievance(
  id: string,
  token: string,
): Promise<{ grievance_id: string; status: string }> {
  return postJson(`/api/officer/grievances/${encodeURIComponent(id)}/reopen`, token)
}

export function closeIncident(
  code: string,
  resolution_text: string,
  token: string,
  grievance_ids: string[] = [],
): Promise<{ incident_code: string; closed: string[]; skipped: string[] }> {
  return postJson(`/api/officer/incidents/${encodeURIComponent(code)}/close`, token, {
    resolution_text,
    grievance_ids,
  })
}

// ---- Public reference data (no auth required) ------------------------------

export async function getRefCategories(): Promise<RefCategory[]> {
  const res = await fetch(`${API_BASE}/api/reference/categories`, { headers: { Accept: 'application/json' } })
  if (!res.ok) await parseError(res)
  return ((await res.json()) as { categories: RefCategory[] }).categories ?? []
}

export async function getRefDepartments(): Promise<RefDepartment[]> {
  const res = await fetch(`${API_BASE}/api/reference/departments`, { headers: { Accept: 'application/json' } })
  if (!res.ok) await parseError(res)
  return ((await res.json()) as { departments: RefDepartment[] }).departments ?? []
}

export async function getRefTalukas(): Promise<RefTaluka[]> {
  const res = await fetch(`${API_BASE}/api/reference/talukas`, { headers: { Accept: 'application/json' } })
  if (!res.ok) await parseError(res)
  return ((await res.json()) as { taluka_ids: RefTaluka[] }).taluka_ids ?? []
}

// ===========================================================================
// Resolution-layer officer tools (department tasks + workflow controls).
// These map 1:1 to the resolution endpoints in officer.py. Additive only —
// the existing functions above are unchanged.
// ===========================================================================

import type { DepartmentTask, Priority, TaskStatus } from './types'

/** GET the department task(s) + their status for a grievance. */
export function getTasks(
  id: string,
  token: string,
): Promise<{ grievance_id: string; tasks: DepartmentTask[] }> {
  return getJson(`/api/officer/grievances/${encodeURIComponent(id)}/tasks`, token)
}

/** Create/record a department work order (dispatch a field team). */
export function dispatchFieldTeam(
  id: string,
  token: string,
  body: {
    action_type?: string | null
    department_id?: string | null
    notes?: string | null
    due_days?: number | null
  } = {},
): Promise<{
  grievance_id: string
  task_id: string
  status: string
  action_type: string
  department_id: string
}> {
  return postJson(`/api/officer/grievances/${encodeURIComponent(id)}/dispatch`, token, body)
}

/** Transition a department task (status=done triggers the citizen-confirm step). */
export function setTaskStatus(
  taskId: string,
  status: TaskStatus,
  token: string,
  notes?: string | null,
): Promise<{ task_id: string; grievance_id: string; status: string; confirmation_notified: unknown }> {
  return postJson(`/api/officer/tasks/${encodeURIComponent(taskId)}/status`, token, {
    status,
    notes: notes ?? null,
  })
}

/** Reassign the responsible department. */
export function rerouteDepartment(
  id: string,
  department_id: string,
  reason: string | null,
  token: string,
): Promise<{ grievance_id: string; responsible_department_id: string }> {
  return postJson(`/api/officer/grievances/${encodeURIComponent(id)}/reroute-department`, token, {
    department_id,
    reason,
  })
}

/** Change the grievance priority (LOW | MEDIUM | HIGH | CRITICAL). */
export function changePriority(
  id: string,
  priority: Priority,
  token: string,
): Promise<{ grievance_id: string; priority: string }> {
  return postJson(`/api/officer/grievances/${encodeURIComponent(id)}/priority`, token, { priority })
}

/** Escalate to a higher authority. */
export function escalateToAuthority(
  id: string,
  authority: string,
  reason: string | null,
  token: string,
): Promise<{ grievance_id: string; escalated_to: string }> {
  return postJson(`/api/officer/grievances/${encodeURIComponent(id)}/escalate`, token, {
    authority,
    reason,
  })
}

/** Open the human-only protected flow for a sensitive / identity-hidden case. */
export function startProtectedReview(
  id: string,
  token: string,
): Promise<{ grievance_id: string; status: string }> {
  return postJson(`/api/officer/grievances/${encodeURIComponent(id)}/protected-review`, token)
}

/** Record an evidence request (audit only — no PII stored). */
export function requestEvidence(
  id: string,
  note: string,
  token: string,
): Promise<{ grievance_id: string; requested: boolean }> {
  return postJson(`/api/officer/grievances/${encodeURIComponent(id)}/request-evidence`, token, { note })
}

/** The human close path — the only close path for locked / sensitive cases. */
export function humanClose(
  id: string,
  resolution_text: string,
  token: string,
): Promise<{ grievance_id: string; status: string; resolution_actor: string }> {
  return postJson(`/api/officer/grievances/${encodeURIComponent(id)}/close`, token, {
    resolution_text,
  })
}
