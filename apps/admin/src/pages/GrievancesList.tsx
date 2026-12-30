import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Search, SlidersHorizontal, X, ChevronDown, Lock, RefreshCw, Camera } from 'lucide-react'
import clsx from 'clsx'
import { useReference } from '../lib/reference'
import LoadMore from '../components/LoadMore'
import { LIST_PAGE_SIZE, usePagedList } from '../lib/usePagedList'
import { getDirectGrievances } from '../lib/api'
import { useI18n } from '../i18n'
import { PageHeader, Spinner, ErrorState, EmptyState } from '../components/common'
import {
  PriorityBadge,
  SensitiveBadge,
  IdentityHiddenBadge,
  SlaBadge,
  HumanStatusBadge,
} from '../components/badges'
import { humanStatus } from '../lib/caseStatus'
import { categoryPriority } from '../data/reference'
import { STATUS_VALUES } from '../lib/types'
import type { DirectGrievance, GrievanceStatus } from '../lib/types'

export default function GrievancesList() {
  const { catLabel, deptName, talukaName, categories, talukas } = useReference()
  const { t, statusLabel } = useI18n()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [open, setOpen] = useState(false)
  // Human queue + protected + every open AI Agent Lane case.

  const q = params.get('q') ?? ''
  const lane = params.get('lane') ?? ''
  const status = params.get('status') ?? ''
  const category = params.get('category_id') ?? ''
  const taluka = params.get('taluka_id') ?? ''
  const sensitiveOnly = params.get('sensitive') === 'true'
  const hiddenOnly = params.get('identity') === 'true'

  const setParam = (key: string, value: string | null) => {
    const next = new URLSearchParams(params)
    if (!value) next.delete(key)
    else next.set(key, value)
    setParams(next, { replace: true })
  }
  const clearAll = () => setParams(new URLSearchParams(), { replace: true })

  const [debounced, setDebounced] = useState(q)
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(q), 300)
    return () => window.clearTimeout(timer)
  }, [q])
  const filters = new URLSearchParams(params)
  filters.delete('q')
  const paged = usePagedList(`grievances:${filters}:${debounced}`, async (token, offset) => {
    const query = new URLSearchParams(params)
    query.delete('q')
    if (debounced) query.set('q', debounced)
    query.set('include_ai','true')
    query.set('limit', String(LIST_PAGE_SIZE))
    query.set('offset', String(offset))
    const result = await getDirectGrievances(token, query)
    return { rows: result.grievances, total: result.total, meta: result }
  }, row => row.grievance_id)
  const { rows, loading, error, refresh: refetch } = paged
  const laneCounts = paged.meta ?? { all: 0, human: 0, ai: 0, proof: 0 }
  const activeCount = [status, category, taluka, sensitiveOnly, hiddenOnly].filter(Boolean).length
  const total = paged.total ?? 0

  const header = (
    <PageHeader
      title={t.live.directLane}
      subtitle={t.live.directLaneSub}
      actions={
        <button onClick={refetch} className="btn-ghost">
          <RefreshCw className="h-4 w-4" />
          {t.live.refresh}
        </button>
      }
    />
  )

  return (
    <div className="space-y-5">
      {header}

      {/* Lane pills — Human Queue vs AI Agent Lane vs 2x Disputed */}
      <div className="flex flex-wrap items-center gap-2">
        {(
          [
            { id: '', label: `All (${laneCounts.all})` },
            { id: 'HUMAN_QUEUE', label: `Human Queue (${laneCounts.human})` },
            { id: 'AI_LANE', label: `AI Agent Lane (${laneCounts.ai})` },
            { id: 'PROOF_REQUIRED', label: `2× Disputed · Inspection. (${laneCounts.proof})` },
          ] as const
        ).map((tab) => (
          <button
            key={tab.id || 'all'}
            onClick={() => setParam('lane', tab.id || null)}
            className={clsx(
              'rounded-full border px-3 py-1.5 text-xs font-medium transition',
              lane === tab.id
                ? 'border-brand-600 bg-brand-600 text-white'
                : 'border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-300',
            )}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Filters */}
      <div className="card p-4">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-[200px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
            <input
              value={q}
              maxLength={100}
              onChange={(e) => setParam('q', e.target.value || null)}
              placeholder={t.topbar.searchPlaceholder}
              className="input w-full pl-9"
              aria-label={t.filters.search}
            />
          </div>
          <button
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            className={clsx('btn-ghost shrink-0', open && 'bg-zinc-100 dark:bg-zinc-800')}
          >
            <SlidersHorizontal className="h-4 w-4 text-zinc-400" />
            {t.filters.title}
            {activeCount > 0 && (
              <span className="flex h-5 min-w-5 items-center justify-center rounded-full bg-brand-600 px-1.5 text-[11px] font-semibold text-white">
                {activeCount}
              </span>
            )}
            <ChevronDown className={clsx('h-4 w-4 text-zinc-400 transition', open && 'rotate-180')} />
          </button>
          <span className="hidden shrink-0 text-xs text-zinc-500 sm:block">
            {rows.length} / {total} {t.common.results}
          </span>
        </div>

        {open && (
          <div className="mt-4 animate-slide-down border-t border-zinc-200 pt-4 dark:border-zinc-800">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              <FilterSelect
                label={t.filters.status}
                value={status}
                onChange={(v) => setParam('status', v)}
                options={[
                  { value: '', label: t.common.all },
                  ...STATUS_VALUES.map((s) => ({ value: s, label: s === 'RESOLVED_PENDING_ACK' ? 'Awaiting citizen confirmation' : statusLabel(s as GrievanceStatus) })),
                ]}
              />
              <FilterSelect
                label={t.filters.category}
                value={category}
                onChange={(v) => setParam('category_id', v)}
                options={[
                  { value: '', label: t.common.all },
                  ...categories.map((c) => ({ value: c.category_id, label: `${c.category_id} · ${c.label}` })),
                ]}
              />
              <FilterSelect
                label={t.filters.taluka}
                value={taluka}
                onChange={(v) => setParam('taluka_id', v)}
                options={[
                  { value: '', label: t.common.all },
                  ...talukas.map((x) => ({ value: x.taluka_id, label: x.taluka_name })),
                ]}
              />
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-4">
              <label className="flex cursor-pointer items-center gap-2 text-sm text-zinc-700 dark:text-zinc-300">
                <input
                  type="checkbox"
                  checked={sensitiveOnly}
                  onChange={(e) => setParam('sensitive', e.target.checked ? 'true' : null)}
                  className="h-4 w-4 rounded border-zinc-300 text-brand-600 focus:ring-brand-500 dark:border-zinc-600 dark:bg-zinc-800"
                />
                {t.badges.sensitive}
              </label>
              <label className="flex cursor-pointer items-center gap-2 text-sm text-zinc-700 dark:text-zinc-300">
                <input
                  type="checkbox"
                  checked={hiddenOnly}
                  onChange={(e) => setParam('identity', e.target.checked ? 'true' : null)}
                  className="h-4 w-4 rounded border-zinc-300 text-brand-600 focus:ring-brand-500 dark:border-zinc-600 dark:bg-zinc-800"
                />
                {t.badges.identityHidden}
              </label>
              {(activeCount > 0 || q) && (
                <button
                  onClick={clearAll}
                  className="ml-auto flex items-center gap-1 text-xs font-medium text-zinc-500 hover:text-zinc-700 dark:hover:text-zinc-300"
                >
                  <X className="h-3.5 w-3.5" />
                  {t.common.clearFilters}
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Table */}
      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-sm">
            <thead>
              <tr className="border-b border-zinc-200 bg-zinc-50 text-left text-[11px] font-semibold uppercase tracking-eyebrow text-zinc-400 dark:border-zinc-800 dark:bg-zinc-900/60">
                <th className="px-4 py-3">{t.table.grv}</th>
                <th className="px-4 py-3">{t.table.status}</th>
                <th className="px-4 py-3">{t.table.category}</th>
                <th className="px-4 py-3">{t.table.department}</th>
                <th className="px-4 py-3">{t.table.taluka}</th>
                <th className="px-4 py-3">{t.table.priority}</th>
                <th className="px-4 py-3">{t.live.sla}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {rows.map((g) => (
                <Row key={g.grievance_id} g={g} onClick={() => navigate(g.work_order_id ? `/resolver/work-orders/${g.work_order_id}` : `/grievances/${g.grievance_id}`)}
                  catLabel={catLabel(g.category_id)}
                  deptName={deptName(g.responsible_department_id)}
                  talukaName={talukaName(g.taluka_id)}
                />
              ))}
            </tbody>
          </table>
        </div>
        {!rows.length && (error ? <ErrorState title={error} onRetry={refetch}/> :
          loading ? <Spinner label={t.common.loading}/> :
            <EmptyState title={t.live.noDirectCases} hint={t.common.noResultsHint}/>)}
      </div>
      <LoadMore shown={rows.length} total={paged.total} loading={loading} more={paged.more} error={rows.length ? error : undefined}/>
    </div>
  )
}

function Row({
  g,
  onClick,
  catLabel,
  deptName,
  talukaName,
}: {
  g: DirectGrievance
  onClick: () => void
  catLabel: string
  deptName: string
  talukaName: string
}) {
  return (
    <tr onClick={onClick} className="cursor-pointer transition hover:bg-zinc-50 dark:hover:bg-zinc-800/50">
      <td className="px-4 py-3">
        <div className="flex items-center gap-2 font-mono text-xs font-semibold text-zinc-700 dark:text-zinc-300">
          {(g.sensitive || g.identity_hiding) && <Lock className="h-3 w-3 text-red-500" />}#{g.grievance_id}
        </div>
        {g.incident_code && <div className="mt-1 font-mono text-[11px] text-zinc-500">#{g.incident_code}</div>}
        <div className="mt-1 flex flex-wrap items-center gap-1">
          {!g.routing_lane && <span className="text-xs text-zinc-500">Awaiting routing</span>}
          {g.routing_lane === 'AI_LANE' && (
            <span className="inline-flex items-center rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300">
              AI Agent
            </span>
          )}
          {g.routing_lane === 'HUMAN_QUEUE' && (
            <span className="inline-flex items-center rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-700 dark:bg-amber-500/15 dark:text-amber-300">
              Human Queue
            </span>
          )}
          {(g.dispute_count ?? 0) > 0 && (
            <span
              className={clsx(
                'inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold',
                (g.dispute_count ?? 0) >= 1
                  ? 'bg-red-50 text-red-700 dark:bg-red-500/15 dark:text-red-300'
                  : 'bg-orange-50 text-orange-700 dark:bg-orange-500/15 dark:text-orange-300',
              )}
            >
              Disputed {g.dispute_count}×{(g.dispute_count ?? 0) >= 1 ? ' · Inspection' : ''}
            </span>
          )}
          {g.sensitive && <SensitiveBadge />}
          {g.identity_hiding && <IdentityHiddenBadge />}
          {(g.attachment_count ?? 0) > 0 && (
            <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">
              <Camera className="h-3 w-3" />
              {g.attachment_count}
            </span>
          )}
        </div>
      </td>
      <td className="px-4 py-3">
        <HumanStatusBadge s={humanStatus(g)} />
      </td>
      <td className="px-4 py-3">
        <div className="max-w-[240px] truncate text-zinc-700 dark:text-zinc-300">{catLabel}</div>
        <div className="text-[11px] text-zinc-400">{g.category_id}</div>
      </td>
      <td className="px-4 py-3">
        <div className="max-w-[180px] truncate text-zinc-600 dark:text-zinc-400">{deptName}</div>
      </td>
      <td className="px-4 py-3 text-zinc-600 dark:text-zinc-400">{talukaName}</td>
      <td className="px-4 py-3">
        <PriorityBadge priority={g.priority ?? categoryPriority(g.category_id)} />
      </td>
      <td className="px-4 py-3">
        <SlaBadge slaDueAt={g.sla_due_at} status={g.status} />
      </td>
    </tr>
  )
}

function FilterSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string
  value: string
  onChange: (v: string | null) => void
  options: { value: string; label: string }[]
}) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[11px] font-medium uppercase tracking-wide text-zinc-400">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value || null)}
        className="input cursor-pointer"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  )
}
