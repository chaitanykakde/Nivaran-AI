import clsx from 'clsx'
import { useNavigate } from 'react-router-dom'
import {
  Inbox,
  Timer,
  CheckCircle2,
  AlertOctagon,
  ShieldAlert,
  CalendarClock,
  ArrowUpRight,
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
  /** Small muted caption under the number. */
  hint?: string
  /** 0..1 share of total, drawn as a thin meter. */
  share?: number
  to?: string
}

export function StatCards({ stats }: { stats: StatsResponse }) {
  const { t } = useI18n()
  const navigate = useNavigate()

  const total = Math.max(1, stats.totals.grievances)
  const pct = (n: number) => `${Math.round((n / total) * 100)}% ${t.common.of} ${total}`
  const resolutionRate = Math.round((stats.by_status.RESOLVED / total) * 100)

  const cards: Stat[] = [
    {
      key: 'open',
      label: t.stats.open,
      value: stats.by_status.SUBMITTED,
      icon: Inbox,
      accent: 'text-zinc-600 bg-zinc-100 dark:text-zinc-300 dark:bg-zinc-500/15',
      hint: pct(stats.by_status.SUBMITTED),
      share: stats.by_status.SUBMITTED / total,
      to: '/grievances?status=SUBMITTED',
    },
    {
      key: 'review',
      label: t.stats.inReview,
      value: stats.by_status.IN_REVIEW,
      icon: Timer,
      accent: 'text-amber-700 bg-amber-100 dark:text-amber-300 dark:bg-amber-500/15',
      hint: pct(stats.by_status.IN_REVIEW),
      share: stats.by_status.IN_REVIEW / total,
      to: '/grievances?status=IN_REVIEW',
    },
    {
      key: 'resolved',
      label: t.stats.resolved,
      value: stats.by_status.RESOLVED,
      icon: CheckCircle2,
      accent: 'text-green-700 bg-green-100 dark:text-green-300 dark:bg-green-500/15',
      hint: `${resolutionRate}% ${t.stats.resolutionRate}`,
      share: stats.by_status.RESOLVED / total,
      to: '/grievances?status=RESOLVED',
    },
    {
      key: 'disputed',
      label: t.stats.disputed,
      value: stats.by_status.DISPUTED,
      icon: AlertOctagon,
      accent: 'text-red-600 bg-red-100 dark:text-red-300 dark:bg-red-500/15',
      hint: pct(stats.by_status.DISPUTED),
      share: stats.by_status.DISPUTED / total,
      to: '/grievances?status=DISPUTED',
    },
    {
      key: 'human',
      label: t.stats.humanReviewQueue,
      value: stats.human_review_queue,
      icon: ShieldAlert,
      accent: 'text-brand-600 bg-brand-100 dark:text-brand-300 dark:bg-brand-500/15',
      hint: t.stats.awaitingReview,
      share: stats.human_review_queue / total,
      to: '/grievances?human_review=true',
    },
    {
      key: 'sla',
      label: t.stats.slaBreaches,
      value: stats.sla_breaches,
      icon: CalendarClock,
      accent: 'text-amber-700 bg-amber-100 dark:text-amber-300 dark:bg-amber-500/15',
      hint: t.stats.pastDue,
      share: stats.sla_breaches / total,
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
              'group card animate-fade-in flex flex-col p-4 text-left',
              clickable && 'lift cursor-pointer',
            )}
          >
            <div className="flex items-start justify-between gap-2">
              <span className="line-clamp-2 min-h-[2.2em] text-[11px] font-medium uppercase leading-tight tracking-wide text-zinc-400">
                {c.label}
              </span>
              <span
                className={clsx(
                  'flex h-8 w-8 shrink-0 items-center justify-center rounded-lg',
                  c.accent,
                )}
              >
                <Icon className="h-[18px] w-[18px]" />
              </span>
            </div>

            <div className="mt-2 flex items-end gap-1.5">
              <span className="text-[28px] font-semibold leading-none tabular-nums text-zinc-900 dark:text-zinc-50">
                <CountUp value={c.value} />
              </span>
              {clickable && (
                <ArrowUpRight className="mb-0.5 h-3.5 w-3.5 text-zinc-300 opacity-0 transition group-hover:opacity-100 dark:text-zinc-600" />
              )}
            </div>

            {/* thin share meter */}
            <div className="mt-3 h-1 w-full overflow-hidden rounded-full bg-zinc-100 dark:bg-zinc-800">
              <div
                className="h-full rounded-full bg-brand-500/70 transition-all duration-500"
                style={{ width: `${Math.min(100, Math.round((c.share ?? 0) * 100))}%` }}
              />
            </div>
            {c.hint && <div className="mt-1.5 text-[11px] text-zinc-400">{c.hint}</div>}
          </button>
        )
      })}
    </div>
  )
}
