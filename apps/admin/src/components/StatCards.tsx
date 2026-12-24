import clsx from 'clsx'
import { useNavigate } from 'react-router-dom'
import {
  Inbox,
  Timer,
  CheckCircle2,
  AlertOctagon,
  ShieldAlert,
  CalendarClock,
  type LucideIcon,
} from 'lucide-react'
import type { StatsResponse } from '../lib/types'
import { useI18n } from '../i18n'

interface Stat {
  key: string
  label: string
  value: number
  icon: LucideIcon
  accent: string
  to?: string
}

export function StatCards({ stats }: { stats: StatsResponse }) {
  const { t } = useI18n()
  const navigate = useNavigate()

  const cards: Stat[] = [
    {
      key: 'open',
      label: t.stats.open,
      value: stats.by_status.SUBMITTED,
      icon: Inbox,
      accent: 'text-slate-600 bg-slate-100 dark:text-slate-300 dark:bg-slate-500/15',
      to: '/grievances?status=SUBMITTED',
    },
    {
      key: 'review',
      label: t.stats.inReview,
      value: stats.by_status.IN_REVIEW,
      icon: Timer,
      accent: 'text-amber-600 bg-amber-100 dark:text-amber-300 dark:bg-amber-500/15',
      to: '/grievances?status=IN_REVIEW',
    },
    {
      key: 'resolved',
      label: t.stats.resolved,
      value: stats.by_status.RESOLVED,
      icon: CheckCircle2,
      accent: 'text-emerald-600 bg-emerald-100 dark:text-emerald-300 dark:bg-emerald-500/15',
      to: '/grievances?status=RESOLVED',
    },
    {
      key: 'disputed',
      label: t.stats.disputed,
      value: stats.by_status.DISPUTED,
      icon: AlertOctagon,
      accent: 'text-red-600 bg-red-100 dark:text-red-300 dark:bg-red-500/15',
      to: '/grievances?status=DISPUTED',
    },
    {
      key: 'human',
      label: t.stats.humanReviewQueue,
      value: stats.human_review_queue,
      icon: ShieldAlert,
      accent: 'text-violet-600 bg-violet-100 dark:text-violet-300 dark:bg-violet-500/15',
      to: '/grievances?human_review=true',
    },
    {
      key: 'sla',
      label: t.stats.slaBreaches,
      value: stats.sla_breaches,
      icon: CalendarClock,
      accent: 'text-orange-600 bg-orange-100 dark:text-orange-300 dark:bg-orange-500/15',
    },
  ]

  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 xl:grid-cols-6">
      {cards.map((c) => {
        const Icon = c.icon
        const clickable = Boolean(c.to)
        return (
          <button
            key={c.key}
            type="button"
            disabled={!clickable}
            onClick={() => c.to && navigate(c.to)}
            className={clsx(
              'card p-4 text-left transition',
              clickable && 'hover:-translate-y-0.5 hover:shadow-md cursor-pointer',
            )}
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-zinc-500">{c.label}</span>
              <span className={clsx('flex h-7 w-7 items-center justify-center rounded-lg', c.accent)}>
                <Icon className="h-4 w-4" />
              </span>
            </div>
            <div className="mt-2 text-2xl font-semibold tabular-nums text-zinc-900 dark:text-zinc-50">
              {c.value}
            </div>
          </button>
        )
      })}
    </div>
  )
}
