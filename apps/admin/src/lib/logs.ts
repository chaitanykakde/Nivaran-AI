// ---------------------------------------------------------------------------
// Global activity log — flattens every per-grievance audit entry into one
// chronological feed (the transparency/accountability centerpiece). Reads the
// store's grievances (seed + live officer actions); never mutates them.
// ---------------------------------------------------------------------------

import type { AuditActor, Grievance } from './types'

export interface LogRow {
  id: string
  grievance_id: string
  category_label: string
  taluka: string
  actor: AuditActor
  /** Best-available officer identity for officer rows (email or name). */
  officer?: string | null
  action: string
  detail?: string
  model_meta?: Record<string, unknown> | null
  created_at: string // ISO
}

/** Pull an officer email out of a detail string, if present (e.g. "Assigned to x@y"). */
function officerFromDetail(detail?: string): string | null {
  if (!detail) return null
  const m = detail.match(/[\w.+-]+@[\w.-]+\.\w+/)
  return m ? m[0] : null
}

/** Compact initials for an email/name, e.g. "s.deshmukh@…" → "SD". */
export function officerInitials(id?: string | null): string {
  if (!id) return 'OF'
  const local = id.split('@')[0]
  const parts = local.split(/[._-]+/).filter(Boolean)
  const letters = (parts.length >= 2 ? [parts[0][0], parts[1][0]] : [local[0], local[1] ?? '']).join('')
  return letters.toUpperCase() || 'OF'
}

/** Flatten all audit trails into a single newest-first feed. */
export function buildLogRows(grievances: Grievance[]): LogRow[] {
  const rows: LogRow[] = []
  for (const g of grievances) {
    for (const e of g.audit) {
      rows.push({
        id: e.id,
        grievance_id: g.grievance_id,
        category_label: g.category_label,
        taluka: g.broad_location_taluka,
        actor: e.actor,
        officer:
          e.actor === 'officer'
            ? officerFromDetail(e.detail) ?? g.assigned_officer ?? null
            : null,
        action: e.action,
        detail: e.detail,
        model_meta: e.model_meta,
        created_at: e.created_at,
      })
    }
  }
  rows.sort((a, b) => +new Date(b.created_at) - +new Date(a.created_at))
  return rows
}

/** Distinct action names present in the feed (for the action filter). */
export function distinctActions(rows: LogRow[]): string[] {
  return Array.from(new Set(rows.map((r) => r.action))).sort()
}

/** Friendly, human-readable label for a technical action name. */
export function actionLabel(action: string): string {
  const map: Record<string, string> = {
    'grievance.committed': 'Committed',
    'grievance.routed': 'Routed',
    'policy.human_review_required': 'Human review required',
    'grievance.in_review': 'In review',
    assigned: 'Assigned',
    'grievance.resolved': 'Resolved',
    'grievance.reopened': 'Reopened',
    'grievance.disputed': 'Disputed',
    'grievance.closed': 'Closed',
    'priority.changed': 'Priority changed',
    'status.changed': 'Status changed',
    feedback: 'Feedback',
  }
  return map[action] ?? action
}

function metaToText(meta?: Record<string, unknown> | null): string {
  if (!meta) return ''
  return Object.entries(meta)
    .map(([k, v]) => `${k}=${String(v)}`)
    .join(' · ')
}

/** Compact key→value pairs for inline chips (department, confidence, model…). */
export function metaChips(meta?: Record<string, unknown> | null): { k: string; v: string }[] {
  if (!meta) return []
  return Object.entries(meta).map(([k, v]) => ({ k, v: String(v) }))
}

function csvCell(s: string): string {
  const needsQuote = /[",\n]/.test(s)
  const escaped = s.replace(/"/g, '""')
  return needsQuote ? `"${escaped}"` : escaped
}

/** Serialize filtered rows to CSV text. */
export function logsToCsv(rows: LogRow[]): string {
  const header = ['timestamp', 'actor', 'action', 'grievance_id', 'category', 'taluka', 'detail', 'model_meta']
  const lines = [header.join(',')]
  for (const r of rows) {
    lines.push(
      [
        r.created_at,
        r.actor === 'AI_SYSTEM' ? 'AI_SYSTEM' : 'OFFICER',
        r.action,
        r.grievance_id,
        r.category_label,
        r.taluka,
        r.detail ?? '',
        metaToText(r.model_meta),
      ]
        .map((c) => csvCell(String(c)))
        .join(','),
    )
  }
  return lines.join('\n')
}

/** Trigger a client-side CSV download (no backend). */
export function downloadCsv(filename: string, csv: string): void {
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

function sameDay(a: Date, b: Date): boolean {
  return (
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate()
  )
}

export interface LogStats {
  today: number
  ai: number
  officer: number
  total: number
}

export function computeLogStats(rows: LogRow[]): LogStats {
  const now = new Date()
  let today = 0
  let ai = 0
  let officer = 0
  for (const r of rows) {
    if (sameDay(new Date(r.created_at), now)) today++
    if (r.actor === 'AI_SYSTEM') ai++
    else officer++
  }
  return { today, ai, officer, total: rows.length }
}
