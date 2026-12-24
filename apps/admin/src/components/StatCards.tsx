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
import { CountUp } from './common'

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
      accent: 'text-zinc-600 bg-zinc-100 dark:text-zinc-300 dark:bg-zinc-500/15',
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
      accent: 'text-green-700 bg-green-100 dark:text-green-300 dark:bg-green-500/15',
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
      accent: 'text-brand-600 bg-brand-100 dark:text-brand-300 dark:bg-brand-500/15',
      to: '/grievances?human_review=true',
    },
    {
      key: 'sla',
      label: t.stats.slaBreaches,
      value: stats.sla_breaches,
      icon: CalendarClock,
      accent: 'text-amber-700 bg-amber-100 dark:text-amber-300 dark:bg-amber-500/15',
    },
  ]

  return (
    <div className="grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 xl:grid-cols-6">
      {cards.map((c, i) => {
        const Icon = c.icon
        const clickable = Boolean(c.to)
        return (
          <button
            key={c.key}
            type="button"
            disabled={!clickable}
            onClick={() => c.to && navigate(c.to)}
            style={{ animationDelay: `${i * 45}ms` }}
            className={clsx(
              'card animate-fade-in p-4 text-left',
              clickable && 'lift cursor-pointer',
            )}
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-zinc-500">{c.label}</span>
              <span className={clsx('flex h-7 w-7 items-center justify-center rounded-lg', c.accent)}>
                <Icon className="h-4 w-4" />
              </span>
            </div>
            <div className="mt-2 text-2xl font-semibold tabular-nums text-zinc-900 dark:text-zinc-50">
              <CountUp value={c.value} />
            </div>
          </button>
        )
      })}
    </div>
  )
}
