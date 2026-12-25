import { Link } from 'react-router-dom'
import { ScrollText, UserCog, ArrowUpRight } from 'lucide-react'
import { useToast } from '../lib/toast'
import { useI18n } from '../i18n'
import { PageHeader, EmptyState } from '../components/common'
import { Tag } from '../components/badges'
import { formatDateTime, timeAgo } from '../lib/format'

// Session activity log — the officer actions taken against the live API during
// this signed-in session (resolve / assign / reopen / incident close).
export default function Logs() {
  const { activity } = useToast()
  const { t } = useI18n()

  return (
    <div className="space-y-5">
      <PageHeader title={t.nav.logs} subtitle={t.logs.subtitle} />

      <div className="card overflow-hidden">
        <div className="flex items-center gap-2 border-b border-zinc-200 px-5 py-4 dark:border-zinc-800">
          <ScrollText className="h-4 w-4 text-zinc-400" />
          <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">{t.logs.title}</h3>
          <span className="ml-auto text-xs text-zinc-500">
            {activity.length} {t.logs.showingEvents}
          </span>
        </div>

        {activity.length === 0 ? (
          <EmptyState title={t.logs.noResults} hint={t.logs.subtitle} />
        ) : (
          <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
            {activity.map((e) => (
              <li key={e.id} className="flex items-start gap-3 px-5 py-3.5">
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-100 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
                  <UserCog className="h-4 w-4" />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Tag label={e.action} />
                    <Link
                      to={`/grievances/${e.target}`}
                      className="group inline-flex items-center gap-1 font-mono text-xs font-semibold text-brand-600 transition hover:text-brand-700 dark:text-brand-400"
                    >
                      #{e.target}
                      <ArrowUpRight className="h-3 w-3 opacity-0 transition group-hover:opacity-100" />
                    </Link>
                  </div>
                  {e.detail && <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">{e.detail}</p>}
                  <div className="mt-1 text-[11px] text-zinc-400">
                    {e.officer} · {timeAgo(e.created_at)} · {formatDateTime(e.created_at)}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
