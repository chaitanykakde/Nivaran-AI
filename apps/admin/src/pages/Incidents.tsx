import { Link } from 'react-router-dom'
import { Layers, MapPin, ChevronRight } from 'lucide-react'
import { useStore } from '../lib/store'
import { useI18n } from '../i18n'
import { PageHeader, EmptyState } from '../components/common'
import { timeAgo } from '../lib/format'

export default function Incidents() {
  const { incidents } = useStore()
  const { t } = useI18n()

  return (
    <div className="space-y-5">
      <PageHeader title={t.incidents.title} subtitle={t.incidents.subtitle} />

      {incidents.length === 0 ? (
        <EmptyState title={t.common.noResults} />
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {incidents.map((inc) => (
            <Link
              key={inc.incident_id}
              to={`/incidents/${inc.incident_id}`}
              className="card group p-5 transition hover:-translate-y-0.5 hover:shadow-md"
            >
              <div className="flex items-start justify-between">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-100 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
                  <Layers className="h-5 w-5" />
                </div>
                <span className="rounded-full bg-zinc-100 px-2.5 py-1 text-xs font-semibold text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">
                  {inc.size} {t.incidents.members}
                </span>
              </div>
              <div className="mt-3 font-mono text-sm font-semibold text-zinc-800 dark:text-zinc-200">
                #{inc.incident_id}
              </div>
              <div className="mt-1 truncate text-sm text-zinc-600 dark:text-zinc-400">{inc.category_label}</div>
              <div className="mt-3 flex items-center justify-between text-xs text-zinc-500">
                <span className="flex items-center gap-1">
                  <MapPin className="h-3.5 w-3.5" />
                  {inc.taluka}
                </span>
                <span className="flex items-center gap-1 text-brand-600 group-hover:gap-2 dark:text-brand-400">
                  {timeAgo(inc.created_at)}
                  <ChevronRight className="h-3.5 w-3.5 transition-all" />
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
