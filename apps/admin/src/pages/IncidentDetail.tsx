import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Layers, MapPin, ChevronRight } from 'lucide-react'
import { useStore } from '../lib/store'
import { useI18n } from '../i18n'
import { PageHeader, EmptyState } from '../components/common'
import { StatusBadge, PriorityBadge, HumanReviewBadge } from '../components/badges'
import { timeAgo } from '../lib/format'

export default function IncidentDetail() {
  const { id = '' } = useParams()
  const { getIncident, getGrievance } = useStore()
  const { t } = useI18n()
  const navigate = useNavigate()
  const inc = getIncident(id)

  if (!inc) {
    return (
      <div className="space-y-5">
        <button onClick={() => navigate(-1)} className="btn-ghost w-fit">
          <ArrowLeft className="h-4 w-4" />
          {t.common.back}
        </button>
        <EmptyState title={t.common.noResults} />
      </div>
    )
  }

  const members = inc.member_ids.map((mid) => getGrievance(mid)).filter(Boolean)

  return (
    <div className="space-y-5">
      <button onClick={() => navigate(-1)} className="btn-ghost w-fit">
        <ArrowLeft className="h-4 w-4" />
        {t.common.back}
      </button>

      <PageHeader
        title={`#${inc.incident_id}`}
        subtitle={inc.category_label}
        actions={
          <span className="rounded-full bg-brand-100 px-3 py-1 text-sm font-semibold text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
            {inc.size} {t.incidents.members}
          </span>
        }
      />

      <div className="card flex flex-wrap items-center gap-4 p-5 text-sm">
        <span className="flex items-center gap-2 text-zinc-600 dark:text-zinc-400">
          <Layers className="h-4 w-4 text-zinc-400" />
          {t.incidents.cluster}
        </span>
        <span className="flex items-center gap-2 text-zinc-600 dark:text-zinc-400">
          <MapPin className="h-4 w-4 text-zinc-400" />
          {inc.taluka}
        </span>
        <span className="ml-auto text-xs text-zinc-500">
          {t.incidents.created} {timeAgo(inc.created_at)}
        </span>
      </div>

      <div className="card overflow-hidden">
        <div className="border-b border-zinc-200 px-5 py-4 text-sm font-semibold text-zinc-900 dark:border-zinc-800 dark:text-zinc-100">
          {t.incidents.memberCases}
        </div>
        <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
          {members.map((m) => (
            <li key={m!.grievance_id}>
              <Link
                to={`/grievances/${m!.grievance_id}`}
                className="flex items-center gap-3 px-5 py-3 transition hover:bg-zinc-50 dark:hover:bg-zinc-800/50"
              >
                <div className="min-w-0 flex-1">
                  <div className="font-mono text-xs font-semibold text-zinc-600 dark:text-zinc-400">
                    #{m!.grievance_id}
                  </div>
                  <div className="mt-0.5 truncate text-sm text-zinc-700 dark:text-zinc-300">
                    {m!.scrubbed_summary.slice(0, 90)}…
                  </div>
                </div>
                <div className="hidden items-center gap-2 sm:flex">
                  {m!.human_review && <HumanReviewBadge compact />}
                  <PriorityBadge priority={m!.priority} />
                  <StatusBadge status={m!.status} />
                </div>
                <ChevronRight className="h-4 w-4 text-zinc-400" />
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
