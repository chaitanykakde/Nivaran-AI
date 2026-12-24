import { useMemo } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowUpDown, ChevronLeft, ChevronRight, Layers, Lock } from 'lucide-react'
import { useStore } from '../lib/store'
import { paginate } from '../lib/query'
import { useI18n } from '../i18n'
import { PageHeader, EmptyState } from '../components/common'
import { FilterBar } from '../components/FilterBar'
import { StatusBadge, PriorityBadge, HumanReviewBadge } from '../components/badges'
import { timeAgo } from '../lib/format'
import type { GrievanceListFilters, GrievanceRow } from '../lib/types'

const PAGE_SIZE = 12

export default function GrievancesList() {
  const { grievances } = useStore()
  const { t } = useI18n()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()

  const filters: GrievanceListFilters = useMemo(() => {
    const human = params.get('human_review')
    return {
      status: (params.get('status') as GrievanceListFilters['status']) || undefined,
      category_id: params.get('category_id') || undefined,
      department_id: params.get('department_id') || undefined,
      taluka: params.get('taluka') || undefined,
      priority: (params.get('priority') as GrievanceListFilters['priority']) || undefined,
      human_review: human === 'true' ? true : undefined,
      q: params.get('q') || undefined,
      sort: params.get('sort') || '-submitted_at',
      page: Number(params.get('page') || '1'),
      page_size: PAGE_SIZE,
    }
  }, [params])

  const result = useMemo(() => paginate(grievances, filters), [grievances, filters])

  const setFilter = (patch: Partial<GrievanceListFilters>) => {
    const next = new URLSearchParams(params)
    for (const [k, v] of Object.entries(patch)) {
      if (v === undefined || v === '' || v === false) next.delete(k)
      else next.set(k, String(v))
    }
    // Any filter change resets to page 1 (unless the patch itself sets a page).
    if (!('page' in patch)) next.set('page', '1')
    setParams(next, { replace: true })
  }

  const clearFilters = () => setParams(new URLSearchParams(), { replace: true })

  const toggleSort = (key: string) => {
    const current = filters.sort ?? '-submitted_at'
    const next = current === `-${key}` ? key : `-${key}`
    setFilter({ sort: next })
  }

  const totalPages = Math.max(1, Math.ceil(result.total / PAGE_SIZE))
  const page = result.page

  return (
    <div className="space-y-5">
      <PageHeader title={t.nav.grievances} />

      <FilterBar filters={filters} onChange={setFilter} onClear={clearFilters} resultCount={result.total} />

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[920px] text-sm">
            <thead>
              <tr className="border-b border-zinc-200 bg-zinc-50 text-left text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:border-zinc-800 dark:bg-zinc-900/60">
                <Th onClick={() => toggleSort('grievance_id')} label={t.table.grv} active={filters.sort?.includes('grievance_id')} />
                <Th onClick={() => toggleSort('status')} label={t.table.status} active={filters.sort?.includes('status')} />
                <Th onClick={() => toggleSort('category')} label={t.table.category} active={filters.sort?.includes('category')} />
                <th className="px-4 py-3 font-semibold">{t.table.department}</th>
                <Th onClick={() => toggleSort('taluka')} label={t.table.taluka} active={filters.sort?.includes('taluka')} />
                <Th onClick={() => toggleSort('priority')} label={t.table.priority} active={filters.sort?.includes('priority')} />
                <th className="px-4 py-3 text-center font-semibold">{t.table.humanReview}</th>
                <Th onClick={() => toggleSort('submitted_at')} label={t.table.submitted} active={filters.sort?.includes('submitted_at')} />
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {result.items.map((r) => (
                <Row key={r.grievance_id} row={r} onClick={() => navigate(`/grievances/${r.grievance_id}`)} />
              ))}
            </tbody>
          </table>
        </div>

        {result.items.length === 0 && <EmptyState title={t.common.noResults} hint={t.common.noResultsHint} />}

        {result.total > 0 && (
          <div className="flex items-center justify-between border-t border-zinc-200 px-4 py-3 text-sm text-zinc-500 dark:border-zinc-800">
            <span>
              {t.common.showing} {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, result.total)} {t.common.of}{' '}
              {result.total}
            </span>
            <div className="flex items-center gap-2">
              <button
                className="btn-ghost h-8 px-2 disabled:opacity-40"
                disabled={page <= 1}
                onClick={() => setFilter({ page: page - 1 })}
                aria-label={t.common.prev}
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <span className="tabular-nums">
                {t.common.page} {page} {t.common.of} {totalPages}
              </span>
              <button
                className="btn-ghost h-8 px-2 disabled:opacity-40"
                disabled={page >= totalPages}
                onClick={() => setFilter({ page: page + 1 })}
                aria-label={t.common.next}
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

function Th({ label, onClick, active }: { label: string; onClick: () => void; active?: boolean }) {
  return (
    <th className="px-4 py-3 font-semibold">
      <button
        onClick={onClick}
        className={`flex items-center gap-1 transition hover:text-zinc-800 dark:hover:text-zinc-200 ${
          active ? 'text-brand-600 dark:text-brand-400' : ''
        }`}
      >
        {label}
        <ArrowUpDown className="h-3 w-3 opacity-60" />
      </button>
    </th>
  )
}

function Row({ row, onClick }: { row: GrievanceRow; onClick: () => void }) {
  return (
    <tr
      onClick={onClick}
      className="cursor-pointer transition hover:bg-zinc-50 dark:hover:bg-zinc-800/50"
    >
      <td className="px-4 py-3">
        <div className="flex items-center gap-2 font-mono text-xs font-semibold text-zinc-700 dark:text-zinc-300">
          {row.sensitive && <Lock className="h-3 w-3 text-rose-500" />}#{row.grievance_id}
        </div>
        {row.incident_id && (
          <div className="mt-0.5 flex items-center gap-0.5 text-[11px] text-zinc-400">
            <Layers className="h-3 w-3" />
            {row.incident_id}
          </div>
        )}
      </td>
      <td className="px-4 py-3">
        <StatusBadge status={row.status} />
      </td>
      <td className="px-4 py-3">
        <div className="max-w-[220px] truncate text-zinc-700 dark:text-zinc-300">{row.category_label}</div>
        <div className="text-[11px] text-zinc-400">{row.category_id}</div>
      </td>
      <td className="px-4 py-3">
        <div className="max-w-[180px] truncate text-zinc-600 dark:text-zinc-400">{row.department_name}</div>
      </td>
      <td className="px-4 py-3 text-zinc-600 dark:text-zinc-400">{row.broad_location_taluka}</td>
      <td className="px-4 py-3">
        <PriorityBadge priority={row.priority} />
      </td>
      <td className="px-4 py-3 text-center">{row.human_review ? <HumanReviewBadge compact /> : <span className="text-zinc-300 dark:text-zinc-600">—</span>}</td>
      <td className="px-4 py-3 text-xs text-zinc-500">{timeAgo(row.submitted_at)}</td>
    </tr>
  )
}
