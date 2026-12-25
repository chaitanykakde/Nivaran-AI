import clsx from 'clsx'
import { Lock, ShieldAlert, EyeOff, AlertTriangle, Clock } from 'lucide-react'
import type { GrievanceStatus, Priority } from '../lib/types'
import { useI18n } from '../i18n'
import { isSlaBreached, timeAgo } from '../lib/format'

// Muted, small status badges — the ONLY place semantic color appears.
const STATUS_STYLES: Record<GrievanceStatus, string> = {
  SUBMITTED:
    'bg-zinc-100 text-zinc-600 ring-zinc-200 dark:bg-zinc-500/10 dark:text-zinc-300 dark:ring-zinc-500/25',
  IN_REVIEW:
    'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:ring-amber-500/25',
  RESOLVED:
    'bg-green-50 text-green-700 ring-green-200 dark:bg-green-500/10 dark:text-green-300 dark:ring-green-500/25',
  DISPUTED:
    'bg-red-50 text-red-600 ring-red-200 dark:bg-red-500/10 dark:text-red-300 dark:ring-red-500/25',
  REOPENED:
    'bg-violet-50 text-violet-700 ring-violet-200 dark:bg-violet-500/10 dark:text-violet-300 dark:ring-violet-500/25',
  CLOSED:
    'bg-zinc-100 text-zinc-500 ring-zinc-200 dark:bg-zinc-500/10 dark:text-zinc-400 dark:ring-zinc-500/25',
}

const STATUS_DOT: Record<GrievanceStatus, string> = {
  SUBMITTED: 'bg-zinc-400',
  IN_REVIEW: 'bg-amber-600',
  RESOLVED: 'bg-green-700',
  DISPUTED: 'bg-red-600',
  REOPENED: 'bg-violet-600',
  CLOSED: 'bg-zinc-400',
}

const NEUTRAL =
  'bg-zinc-100 text-zinc-600 ring-zinc-200 dark:bg-zinc-500/10 dark:text-zinc-300 dark:ring-zinc-500/25'

export function StatusBadge({ status }: { status: GrievanceStatus | string }) {
  const { statusLabel } = useI18n()
  const known = status in STATUS_STYLES
  const style = known ? STATUS_STYLES[status as GrievanceStatus] : NEUTRAL
  const dot = known ? STATUS_DOT[status as GrievanceStatus] : 'bg-zinc-400'
  const label = known ? statusLabel(status as GrievanceStatus) : prettify(status)
  return (
    <span className={clsx('chip', style)}>
      <span className={clsx('h-1.5 w-1.5 rounded-full', dot)} />
      {label}
    </span>
  )
}

// Priority — same muted scale: calm neutral → amber → red, no rainbow.
const PRIORITY_STYLES: Record<Priority, string> = {
  LOW: 'bg-zinc-100 text-zinc-500 ring-zinc-200 dark:bg-zinc-500/10 dark:text-zinc-400 dark:ring-zinc-500/25',
  MEDIUM:
    'bg-zinc-100 text-zinc-700 ring-zinc-300 dark:bg-zinc-500/10 dark:text-zinc-200 dark:ring-zinc-500/30',
  HIGH: 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:ring-amber-500/25',
  CRITICAL:
    'bg-red-50 text-red-600 ring-red-200 dark:bg-red-500/10 dark:text-red-300 dark:ring-red-500/25',
}

const PRIORITY_DOT: Record<Priority, string> = {
  LOW: 'bg-zinc-400',
  MEDIUM: 'bg-zinc-500',
  HIGH: 'bg-amber-600',
  CRITICAL: 'bg-red-600',
}

export function PriorityBadge({ priority }: { priority: Priority }) {
  const { priorityLabel } = useI18n()
  return (
    <span className={clsx('chip', PRIORITY_STYLES[priority])}>
      <span className={clsx('h-1.5 w-1.5 rounded-full', PRIORITY_DOT[priority])} />
      {priorityLabel(priority)}
    </span>
  )
}

// Human review uses the single brand accent (it is not a status).
export function HumanReviewBadge({ compact = false }: { compact?: boolean }) {
  const { t } = useI18n()
  return (
    <span className="chip bg-brand-50 text-brand-700 ring-brand-200 dark:bg-brand-500/10 dark:text-brand-300 dark:ring-brand-500/25">
      <ShieldAlert className="h-3 w-3" />
      {compact ? '' : t.badges.humanReview}
    </span>
  )
}

// Sensitive lock — muted red as a quiet warning.
export function SensitiveBadge() {
  const { t } = useI18n()
  return (
    <span className="chip bg-red-50 text-red-600 ring-red-200 dark:bg-red-500/10 dark:text-red-300 dark:ring-red-500/25">
      <Lock className="h-3 w-3" />
      {t.badges.sensitive}
    </span>
  )
}

export function IdentityHiddenBadge() {
  const { t } = useI18n()
  return (
    <span className="chip bg-violet-50 text-violet-700 ring-violet-200 dark:bg-violet-500/10 dark:text-violet-300 dark:ring-violet-500/25">
      <EyeOff className="h-3 w-3" />
      {t.badges.identityHidden}
    </span>
  )
}

/** SLA chip — shows the due time, or a breached warning when past due. */
export function SlaBadge({ slaDueAt, status }: { slaDueAt: string | null; status: string }) {
  const { t } = useI18n()
  if (!slaDueAt) return <span className="text-zinc-300 dark:text-zinc-600">—</span>
  const breached = isSlaBreached(slaDueAt, status)
  if (breached) {
    return (
      <span className="chip bg-orange-50 text-orange-700 ring-orange-200 dark:bg-orange-500/10 dark:text-orange-300 dark:ring-orange-500/25">
        <AlertTriangle className="h-3 w-3" />
        {t.badges.slaBreached}
      </span>
    )
  }
  return (
    <span className="chip bg-zinc-100 text-zinc-500 ring-zinc-200 dark:bg-zinc-500/10 dark:text-zinc-400 dark:ring-zinc-500/25">
      <Clock className="h-3 w-3" />
      {timeAgo(slaDueAt)}
    </span>
  )
}

/** Generic neutral pill for arbitrary enum-ish values (lanes, reason codes, etc). */
export function Tag({ label, title }: { label: string; title?: string }) {
  return (
    <span className={clsx('chip', NEUTRAL)} title={title}>
      {prettify(label)}
    </span>
  )
}

export function prettify(s: string): string {
  return s
    .replace(/_/g, ' ')
    .toLowerCase()
    .replace(/\b\w/g, (c) => c.toUpperCase())
}
