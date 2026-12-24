import type { GrievanceStatus, PrivacyMode, Urgency } from './types'

export function urgencyStyle(u?: Urgency | string | null): string {
  switch (u) {
    case 'CRITICAL':
      return 'bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300'
    case 'HIGH':
      return 'bg-orange-100 text-orange-700 dark:bg-orange-950/60 dark:text-orange-300'
    case 'MEDIUM':
      return 'bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300'
    case 'LOW':
      return 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
    default:
      return 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
  }
}

export function privacyStyle(p?: PrivacyMode | null): string {
  switch (p) {
    case 'MASKED_RELAY':
      return 'bg-violet-100 text-violet-700 dark:bg-violet-950/60 dark:text-violet-300'
    case 'IDENTIFIED':
      return 'bg-sky-100 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300'
    case 'ANONYMOUS':
    default:
      return 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
  }
}

export function statusStyle(s?: GrievanceStatus | string | null): string {
  switch (s) {
    case 'RESOLVED':
    case 'CLOSED':
      return 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
    case 'IN_REVIEW':
      return 'bg-sky-100 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300'
    case 'DISPUTED':
      return 'bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300'
    case 'SUBMITTED':
    default:
      return 'bg-brand-100 text-brand-700 dark:bg-brand-950/60 dark:text-brand-300'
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
