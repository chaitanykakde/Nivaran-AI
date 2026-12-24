import { Bot, UserCog } from 'lucide-react'
import type { AuditEntry } from '../lib/types'
import { useI18n } from '../i18n'
import { formatDateTime } from '../lib/format'

export function AuditTimeline({ entries }: { entries: AuditEntry[] }) {
  const { t } = useI18n()
  if (entries.length === 0) {
    return <p className="py-4 text-sm text-zinc-500">{t.detail.noAudit}</p>
  }
  return (
    <ol className="relative space-y-5 pl-2">
      {entries.map((e, i) => {
        const isAi = e.actor === 'AI_SYSTEM'
        return (
          <li key={e.id} className="relative flex gap-3">
            {/* connector line */}
            {i !== entries.length - 1 && (
              <span className="absolute left-[15px] top-8 h-[calc(100%-8px)] w-px bg-zinc-200 dark:bg-zinc-800" />
            )}
            <span
              className={`z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-full ring-4 ring-white dark:ring-zinc-900 ${
                isAi
                  ? 'bg-zinc-100 text-zinc-500 dark:bg-zinc-500/15 dark:text-zinc-300'
                  : 'bg-brand-100 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300'
              }`}
            >
              {isAi ? <Bot className="h-4 w-4" /> : <UserCog className="h-4 w-4" />}
            </span>
            <div className="min-w-0 flex-1 pt-0.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs font-semibold text-zinc-700 dark:text-zinc-300">
                  {e.action}
                </span>
                <span
                  className={`chip ${
                    isAi
                      ? 'bg-zinc-100 text-zinc-600 ring-zinc-200 dark:bg-zinc-500/10 dark:text-zinc-300 dark:ring-zinc-500/25'
                      : 'bg-brand-50 text-brand-700 ring-brand-200 dark:bg-brand-500/10 dark:text-brand-300 dark:ring-brand-500/25'
                  }`}
                >
                  {isAi ? t.badges.aiSystem : t.badges.officer}
                </span>
              </div>
              {e.detail && <p className="mt-0.5 text-sm text-zinc-600 dark:text-zinc-400">{e.detail}</p>}
              {e.model_meta && (
                <code className="mt-1 block truncate rounded bg-zinc-50 px-2 py-1 text-[11px] text-zinc-500 dark:bg-zinc-800/60">
                  {Object.entries(e.model_meta)
                    .map(([k, v]) => `${k}=${String(v)}`)
                    .join(' · ')}
                </code>
              )}
              <time className="mt-1 block text-xs text-zinc-400">{formatDateTime(e.created_at)}</time>
            </div>
          </li>
        )
      })}
    </ol>
  )
}
