import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import clsx from 'clsx'
import { Activity, Bot, Cpu, Download, Search, ShieldCheck, UserCog, ArrowUpRight } from 'lucide-react'
import { useStore } from '../lib/store'
import { useI18n } from '../i18n'
import { PageHeader, EmptyState, CountUp } from '../components/common'
import { formatDateTime, timeAgo } from '../lib/format'
import {
  buildLogRows,
  computeLogStats,
  distinctActions,
  actionLabel,
  metaChips,
  logsToCsv,
  downloadCsv,
  type LogRow,
} from '../lib/logs'

type ActorFilter = 'all' | 'AI_SYSTEM' | 'officer'

export default function Logs() {
  const { grievances } = useStore()
  const { t } = useI18n()
  const navigate = useNavigate()

  const rows = useMemo(() => buildLogRows(grievances), [grievances])
  const stats = useMemo(() => computeLogStats(rows), [rows])
  const actions = useMemo(() => distinctActions(rows), [rows])

  const [actor, setActor] = useState<ActorFilter>('all')
  const [action, setAction] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [q, setQ] = useState('')

  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase()
    const fromTs = from ? new Date(from + 'T00:00:00').getTime() : null
    const toTs = to ? new Date(to + 'T23:59:59').getTime() : null
    return rows.filter((r) => {
      if (actor !== 'all' && r.actor !== actor) return false
      if (action && r.action !== action) return false
      const ts = new Date(r.created_at).getTime()
      if (fromTs !== null && ts < fromTs) return false
      if (toTs !== null && ts > toTs) return false
      if (needle) {
        const hay = `${r.grievance_id} ${r.action} ${actionLabel(r.action)} ${r.detail ?? ''} ${
          r.category_label
        } ${r.taluka}`.toLowerCase()
        if (!hay.includes(needle)) return false
      }
      return true
    })
  }, [rows, actor, action, from, to, q])

  const exportCsv = () => {
    const stamp = new Date().toISOString().slice(0, 10)
    downloadCsv(`nivaran-activity-log-${stamp}.csv`, logsToCsv(filtered))
  }

  return (
    <div className="space-y-5">
      <PageHeader title={t.logs.title} subtitle={t.logs.subtitle} />

      {/* Stat strip */}
      <div className="grid grid-cols-3 gap-3 sm:gap-4">
        <StatTile icon={Activity} label={t.logs.eventsToday} value={stats.today} tone="accent" />
        <StatTile icon={Cpu} label={t.logs.aiDecisions} value={stats.ai} tone="neutral" />
        <StatTile icon={ShieldCheck} label={t.logs.officerActions} value={stats.officer} tone="accent" />
      </div>

      {/* Toolbar */}
      <div className="card p-4">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-[200px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder={t.logs.searchPlaceholder}
              className="input w-full pl-9"
              aria-label={t.logs.searchPlaceholder}
            />
          </div>

          {/* Actor segmented control */}
          <div className="flex items-center gap-0.5 rounded-lg border border-zinc-200 bg-zinc-50 p-0.5 dark:border-zinc-800 dark:bg-zinc-900">
            {([
              ['all', t.logs.actorAll],
              ['AI_SYSTEM', t.logs.actorAi],
              ['officer', t.logs.actorOfficer],
            ] as [ActorFilter, string][]).map(([val, label]) => (
              <button
                key={val}
                onClick={() => setActor(val)}
                className={clsx(
                  'rounded-md px-2.5 py-1.5 text-xs font-medium transition',
                  actor === val
                    ? 'bg-white text-brand-700 shadow-sm dark:bg-zinc-800 dark:text-brand-300'
                    : 'text-zinc-500 hover:text-zinc-700 dark:hover:text-zinc-300',
                )}
                aria-pressed={actor === val}
              >
                {label}
              </button>
            ))}
          </div>

          <select
            value={action}
            onChange={(e) => setAction(e.target.value)}
            className="input cursor-pointer"
            aria-label={t.logs.colAction}
          >
            <option value="">{t.logs.actionAll}</option>
            {actions.map((a) => (
              <option key={a} value={a}>
                {actionLabel(a)}
              </option>
            ))}
          </select>

          <input
            type="date"
            value={from}
            onChange={(e) => setFrom(e.target.value)}
            className="input cursor-pointer"
            aria-label={t.logs.from}
            title={t.logs.from}
          />
          <input
            type="date"
            value={to}
            onChange={(e) => setTo(e.target.value)}
            className="input cursor-pointer"
            aria-label={t.logs.to}
            title={t.logs.to}
          />

          <button onClick={exportCsv} className="btn-primary shrink-0">
            <Download className="h-4 w-4" />
            {t.logs.exportCsv}
          </button>
        </div>
        <div className="mt-2 text-xs text-zinc-500">
          {filtered.length} {t.logs.showingEvents}
        </div>
      </div>

      {/* Feed */}
      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-sm">
            <thead>
              <tr className="border-b border-zinc-200 bg-zinc-50 text-left text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:border-zinc-800 dark:bg-zinc-900/60">
                <th className="px-4 py-3 font-semibold">{t.logs.colWhen}</th>
                <th className="px-4 py-3 font-semibold">{t.logs.colActor}</th>
                <th className="px-4 py-3 font-semibold">{t.logs.colAction}</th>
                <th className="px-4 py-3 font-semibold">{t.logs.colTarget}</th>
                <th className="px-4 py-3 font-semibold">{t.logs.colDetail}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {filtered.slice(0, 300).map((r) => (
                <LogRowView key={r.id} row={r} onOpen={() => navigate(`/grievances/${r.grievance_id}`)} />
              ))}
            </tbody>
          </table>
        </div>
        {filtered.length === 0 && <EmptyState title={t.logs.noResults} />}
      </div>
    </div>
  )
}

function StatTile({
  icon: Icon,
  label,
  value,
  tone,
}: {
  icon: typeof Activity
  label: string
  value: number
  tone: 'accent' | 'neutral'
}) {
  return (
    <div className="card p-4 transition hover:shadow-md">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-zinc-500">{label}</span>
        <span
          className={clsx(
            'flex h-7 w-7 items-center justify-center rounded-lg',
            tone === 'accent'
              ? 'bg-brand-100 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300'
              : 'bg-zinc-100 text-zinc-500 dark:bg-zinc-500/15 dark:text-zinc-300',
          )}
        >
          <Icon className="h-4 w-4" />
        </span>
      </div>
      <div className="mt-2 text-2xl font-semibold tabular-nums text-zinc-900 dark:text-zinc-50">
        <CountUp value={value} />
      </div>
    </div>
  )
}

function ActorCell({ row }: { row: LogRow }) {
  const { t } = useI18n()
  if (row.actor === 'AI_SYSTEM') {
    return (
      <span className="chip bg-zinc-100 text-zinc-600 ring-zinc-200 dark:bg-zinc-500/10 dark:text-zinc-300 dark:ring-zinc-500/25">
        <Bot className="h-3 w-3" />
        {t.logs.aiSystem}
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="flex h-6 w-6 items-center justify-center rounded-full bg-brand-100 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
        <UserCog className="h-3.5 w-3.5" />
      </span>
      <span className="text-xs font-medium text-zinc-600 dark:text-zinc-300">{t.logs.officer}</span>
    </span>
  )
}

function LogRowView({ row, onOpen }: { row: LogRow; onOpen: () => void }) {
  const chips = metaChips(row.model_meta)
  return (
    <tr className="align-top transition hover:bg-zinc-50 dark:hover:bg-zinc-800/50">
      <td className="whitespace-nowrap px-4 py-3">
        <div className="text-zinc-700 dark:text-zinc-300">{timeAgo(row.created_at)}</div>
        <div className="text-[11px] text-zinc-400">{formatDateTime(row.created_at)}</div>
      </td>
      <td className="px-4 py-3">
        <ActorCell row={row} />
      </td>
      <td className="px-4 py-3">
        <span className="font-mono text-xs font-semibold text-zinc-700 dark:text-zinc-300">
          {actionLabel(row.action)}
        </span>
      </td>
      <td className="px-4 py-3">
        <button
          onClick={onOpen}
          className="group inline-flex items-center gap-1 font-mono text-xs font-semibold text-brand-600 transition hover:text-brand-700 dark:text-brand-400"
        >
          #{row.grievance_id}
          <ArrowUpRight className="h-3 w-3 opacity-0 transition group-hover:opacity-100" />
        </button>
      </td>
      <td className="px-4 py-3">
        {row.detail && (
          <p className="max-w-[420px] text-zinc-600 dark:text-zinc-400">{row.detail}</p>
        )}
        {chips.length > 0 && (
          <div className="mt-1.5 flex flex-wrap gap-1">
            {chips.map((c) => (
              <span
                key={c.k}
                className="inline-flex items-center gap-1 rounded-md bg-zinc-100 px-1.5 py-0.5 text-[10px] font-medium text-zinc-500 dark:bg-zinc-800/70 dark:text-zinc-400"
              >
                <span className="text-zinc-400 dark:text-zinc-500">{c.k}</span>
                {c.v}
              </span>
            ))}
          </div>
        )}
      </td>
    </tr>
  )
}
