import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, Layers } from 'lucide-react'
import { useStore } from '../lib/store'
import { computeStats } from '../lib/query'
import { useI18n } from '../i18n'
import { PageHeader } from '../components/common'
import { StatCards } from '../components/StatCards'
import { TrendChart, StatusDonut, CategoryBreakdown, DepartmentBreakdown } from '../components/charts'
import { StatusBadge, PriorityBadge, HumanReviewBadge } from '../components/badges'
import { timeAgo } from '../lib/format'

export default function Dashboard() {
  const { grievances, incidents } = useStore()
  const { t } = useI18n()
  const stats = useMemo(() => computeStats(grievances, incidents.length), [grievances, incidents.length])
  const recent = useMemo(
    () => [...grievances].sort((a, b) => +new Date(b.submitted_at) - +new Date(a.submitted_at)).slice(0, 7),
    [grievances],
  )

  return (
    <div className="space-y-6">
      <PageHeader
        title={t.nav.dashboard}
        subtitle={`${stats.totals.grievances} ${t.stats.totalGrievances.toLowerCase()} · ${stats.totals.incidents} ${t.nav.incidents.toLowerCase()}`}
      />

      <StatCards stats={stats} />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        <TrendChart trend={stats.trend} />
        <StatusDonut byStatus={stats.by_status} />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <CategoryBreakdown data={stats.by_category} />
        <DepartmentBreakdown data={stats.by_department} />
      </div>

      {/* Recent grievances */}
      <div className="card overflow-hidden">
        <div className="flex items-center justify-between border-b border-zinc-200 px-5 py-4 dark:border-zinc-800">
          <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
            {t.charts.recentGrievances}
          </h3>
          <Link
            to="/grievances"
            className="flex items-center gap-1 text-xs font-medium text-brand-600 hover:underline dark:text-brand-400"
          >
            {t.common.viewAll}
            <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </div>
        <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
          {recent.map((g) => (
            <li key={g.grievance_id}>
              <Link
                to={`/grievances/${g.grievance_id}`}
                className="flex items-center gap-3 px-5 py-3 transition hover:bg-zinc-50 dark:hover:bg-zinc-800/50"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-zinc-500">
                      #{g.grievance_id}
                    </span>
                    {g.incident_id && (
                      <span className="flex items-center gap-0.5 text-[11px] text-zinc-400">
                        <Layers className="h-3 w-3" />
                        {g.incident_id}
                      </span>
                    )}
                  </div>
                  <div className="mt-0.5 truncate text-sm text-zinc-700 dark:text-zinc-300">
                    {g.category_label} · {g.broad_location_taluka}
                  </div>
                </div>
                <div className="hidden items-center gap-2 sm:flex">
                  {g.human_review && <HumanReviewBadge compact />}
                  <PriorityBadge priority={g.priority} />
                  <StatusBadge status={g.status} />
                </div>
                <span className="w-16 shrink-0 text-right text-xs text-zinc-400">
                  {timeAgo(g.submitted_at)}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
