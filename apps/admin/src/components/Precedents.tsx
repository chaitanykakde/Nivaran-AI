import { Sparkles } from 'lucide-react'
import type { Precedent } from '../lib/types'
import { useI18n } from '../i18n'
import { StatusBadge } from './badges'

export function Precedents({ items }: { items: Precedent[] }) {
  const { t } = useI18n()
  if (items.length === 0) {
    return <p className="py-4 text-sm text-zinc-500">{t.detail.noPrecedents}</p>
  }
  return (
    <ul className="space-y-3">
      {items.map((p) => {
        const pct = Math.round(p.similarity * 100)
        return (
          <li
            key={p.grievance_id}
            className="rounded-lg border border-zinc-200 p-3 transition hover:border-zinc-300 dark:border-zinc-800 dark:hover:border-zinc-700"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-xs font-semibold text-zinc-600 dark:text-zinc-400">
                #{p.grievance_id}
              </span>
              <span className="flex items-center gap-1 text-xs font-medium text-emerald-600 dark:text-emerald-400">
                <Sparkles className="h-3 w-3" />
                {pct}% {t.detail.similarity}
              </span>
            </div>
            {/* similarity bar */}
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-zinc-100 dark:bg-zinc-800">
              <div className="h-full rounded-full bg-emerald-500" style={{ width: `${pct}%` }} />
            </div>
            <div className="mt-2 flex items-center justify-between gap-2">
              <span className="truncate text-xs text-zinc-500">
                {p.category_label} · {p.taluka}
              </span>
              <StatusBadge status={p.status} />
            </div>
            {p.resolution_note && (
              <p className="mt-2 text-xs italic text-zinc-500">{p.resolution_note}</p>
            )}
          </li>
        )
      })}
    </ul>
  )
}
