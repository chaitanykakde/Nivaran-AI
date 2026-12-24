import type { GrievanceStatus, PrivacyMode, Urgency } from './types'

// Status badges are the ONLY place color beyond the indigo accent appears, and
// they stay muted: amber (#B45309), green (#15803D), red (#DC2626), slate.
const BADGE = {
  amber: 'bg-amber-50 text-amber-700 dark:bg-amber-500/10 dark:text-amber-400',
  green: 'bg-green-50 text-green-700 dark:bg-green-500/10 dark:text-green-400',
  red: 'bg-red-50 text-red-600 dark:bg-red-500/10 dark:text-red-400',
  slate: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
} as const

export function urgencyStyle(u?: Urgency | string | null): string {
  switch (u) {
    case 'CRITICAL':
      return BADGE.red
    case 'HIGH':
      return BADGE.amber
    case 'LOW':
      return BADGE.green
    case 'MEDIUM':
    default:
      return BADGE.slate
  }
}

export function privacyStyle(_p?: PrivacyMode | null): string {
  // Privacy mode is informational, not a severity — keep it neutral.
  return BADGE.slate
}

export function statusStyle(s?: GrievanceStatus | string | null): string {
  switch (s) {
    case 'RESOLVED':
    case 'CLOSED':
      return BADGE.green
    case 'IN_REVIEW':
      return BADGE.amber
    case 'DISPUTED':
      return BADGE.red
    case 'SUBMITTED':
    default:
      return BADGE.slate
  }
}

export function prettyEnum(v?: string | null): string {
  if (!v) return '—'
  return v
    .replace(/_/g, ' ')
    .toLowerCase()
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

export function formatDate(iso?: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}
