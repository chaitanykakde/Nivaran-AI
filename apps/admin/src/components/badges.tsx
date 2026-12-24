import clsx from 'clsx'
import { Lock, ShieldAlert } from 'lucide-react'
import type { GrievanceStatus, Priority } from '../lib/types'
import { useI18n } from '../i18n'

const STATUS_STYLES: Record<GrievanceStatus, string> = {
  SUBMITTED:
    'bg-slate-50 text-slate-700 ring-slate-200 dark:bg-slate-500/10 dark:text-slate-300 dark:ring-slate-500/30',
  IN_REVIEW:
    'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-300 dark:ring-amber-500/30',
  RESOLVED:
    'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-300 dark:ring-emerald-500/30',
  DISPUTED:
    'bg-red-50 text-red-700 ring-red-200 dark:bg-red-500/10 dark:text-red-300 dark:ring-red-500/30',
  CLOSED:
    'bg-zinc-100 text-zinc-600 ring-zinc-200 dark:bg-zinc-500/10 dark:text-zinc-400 dark:ring-zinc-500/30',
}

const STATUS_DOT: Record<GrievanceStatus, string> = {
  SUBMITTED: 'bg-slate-400',
  IN_REVIEW: 'bg-amber-500',
  RESOLVED: 'bg-emerald-500',
  DISPUTED: 'bg-red-500',
  CLOSED: 'bg-zinc-400',
}

export function StatusBadge({ status }: { status: GrievanceStatus }) {
  const { statusLabel } = useI18n()
  return (
    <span className={clsx('chip', STATUS_STYLES[status])}>
      <span className={clsx('h-1.5 w-1.5 rounded-full', STATUS_DOT[status])} />
      {statusLabel(status)}
    </span>
  )
}

const PRIORITY_STYLES: Record<Priority, string> = {
  LOW: 'bg-zinc-100 text-zinc-600 ring-zinc-200 dark:bg-zinc-500/10 dark:text-zinc-400 dark:ring-zinc-500/30',
  MEDIUM:
    'bg-sky-50 text-sky-700 ring-sky-200 dark:bg-sky-500/10 dark:text-sky-300 dark:ring-sky-500/30',
  HIGH: 'bg-orange-50 text-orange-700 ring-orange-200 dark:bg-orange-500/10 dark:text-orange-300 dark:ring-orange-500/30',
  CRITICAL:
    'bg-red-50 text-red-700 ring-red-200 dark:bg-red-500/10 dark:text-red-300 dark:ring-red-500/30',
}

export function PriorityBadge({ priority }: { priority: Priority }) {
  const { priorityLabel } = useI18n()
  return <span className={clsx('chip', PRIORITY_STYLES[priority])}>{priorityLabel(priority)}</span>
}

export function HumanReviewBadge({ compact = false }: { compact?: boolean }) {
  const { t } = useI18n()
  return (
    <span className="chip bg-violet-50 text-violet-700 ring-violet-200 dark:bg-violet-500/10 dark:text-violet-300 dark:ring-violet-500/30">
      <ShieldAlert className="h-3 w-3" />
      {compact ? '' : t.badges.humanReview}
    </span>
  )
}

export function SensitiveBadge() {
  const { t } = useI18n()
  return (
    <span className="chip bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-500/10 dark:text-rose-300 dark:ring-rose-500/30">
      <Lock className="h-3 w-3" />
      {t.badges.sensitive}
    </span>
  )
}
