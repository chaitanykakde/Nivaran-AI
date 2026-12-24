import type { Grievance, GrievanceRow } from './types'

/** Relative "time ago" — compact, demo-friendly. */
export function timeAgo(iso: string, now: Date = new Date('2026-12-24T09:30:00+05:30')): string {
  const diff = now.getTime() - new Date(iso).getTime()
  const abs = Math.abs(diff)
  const min = 60_000
  const hour = 60 * min
  const day = 24 * hour
  if (abs < min) return 'just now'
  if (abs < hour) return `${Math.round(abs / min)}m ago`
  if (abs < day) return `${Math.round(abs / hour)}h ago`
  const d = Math.round(abs / day)
  if (d < 30) return `${d}d ago`
  return `${Math.round(d / 30)}mo ago`
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  })
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/** Short #GRV display (keeps full id but highlights the running number). */
export function shortGrv(id: string): string {
  return `#${id}`
}

/** An open case is SLA-breached if past due and not resolved/closed. */
export function isSlaBreached(g: Grievance, now: Date = new Date('2026-12-24T09:30:00+05:30')): boolean {
  if (!g.sla_due_at) return false
  if (g.status === 'RESOLVED' || g.status === 'CLOSED') return false
  return new Date(g.sla_due_at).getTime() < now.getTime()
}

/** Project a full grievance to the compact list row (what the list API returns). */
export function toRow(g: Grievance): GrievanceRow {
  return {
    grievance_id: g.grievance_id,
    status: g.status,
    category_id: g.category_id,
    category_label: g.category_label,
    department_id: g.responsible_department_id,
    department_name: g.department_name,
    priority: g.priority,
    broad_location_taluka: g.broad_location_taluka,
    sensitive: g.sensitive,
    human_review: g.human_review,
    incident_id: g.incident_id,
    submitted_at: g.submitted_at,
    updated_at: g.updated_at,
  }
}

/** Masked display identity for a case (never a real name). */
export function displayIdentity(g: Grievance): string {
  if (g.privacy_mode === 'IDENTIFIED') return 'Identified citizen'
  return g.anon_relay_token ?? 'ANON'
}
