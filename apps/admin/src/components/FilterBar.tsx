import { useState } from 'react'
import { Search, SlidersHorizontal, X, ChevronDown } from 'lucide-react'
import clsx from 'clsx'
import { useI18n } from '../i18n'
import { CATEGORIES, DEPARTMENTS, TALUKAS } from '../data/reference'
import { STATUS_VALUES, PRIORITY_VALUES } from '../lib/types'
import type { GrievanceListFilters } from '../lib/types'

interface Props {
  filters: GrievanceListFilters
  onChange: (patch: Partial<GrievanceListFilters>) => void
  onClear: () => void
  resultCount: number
}

export function FilterBar({ filters, onChange, onClear, resultCount }: Props) {
  const { t, statusLabel, priorityLabel } = useI18n()

  // Detailed filters that live inside the collapsible panel (search stays out).
  const activeCount = [
    filters.status,
    filters.priority,
    filters.category_id,
    filters.department_id,
    filters.taluka,
    filters.human_review,
  ].filter(Boolean).length

  const hasAny = activeCount > 0 || Boolean(filters.q)
  const [open, setOpen] = useState(false)

  return (
    <div className="card p-4">
      {/* Always-visible row: search + Filters toggle + result count */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
          <input
            value={filters.q ?? ''}
            onChange={(e) => onChange({ q: e.target.value || undefined })}
            placeholder={t.topbar.searchPlaceholder}
            className="input w-full pl-9"
            aria-label={t.filters.search}
          />
        </div>

        <button
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          className={clsx(
            'btn-ghost shrink-0',
            open && 'bg-zinc-100 dark:bg-zinc-800',
          )}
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
          {resultCount} {t.common.results}
        </span>
      </div>

      {/* Collapsible detailed filters */}
      {open && (
        <div className="mt-4 animate-slide-down border-t border-zinc-200 pt-4 dark:border-zinc-800">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
            <Select
              label={t.filters.status}
              value={filters.status ?? ''}
              onChange={(v) => onChange({ status: (v || undefined) as GrievanceListFilters['status'] })}
              options={[
                { value: '', label: t.common.all },
                ...STATUS_VALUES.map((s) => ({ value: s, label: statusLabel(s) })),
              ]}
            />
            <Select
              label={t.filters.priority}
              value={filters.priority ?? ''}
              onChange={(v) => onChange({ priority: (v || undefined) as GrievanceListFilters['priority'] })}
              options={[
                { value: '', label: t.common.all },
                ...PRIORITY_VALUES.map((p) => ({ value: p, label: priorityLabel(p) })),
              ]}
            />
            <Select
              label={t.filters.category}
              value={filters.category_id ?? ''}
              onChange={(v) => onChange({ category_id: v || undefined })}
              options={[
                { value: '', label: t.common.all },
                ...CATEGORIES.map((c) => ({ value: c.category_id, label: `${c.category_id} · ${c.label}` })),
              ]}
            />
            <Select
              label={t.filters.department}
              value={filters.department_id ?? ''}
              onChange={(v) => onChange({ department_id: v || undefined })}
              options={[
                { value: '', label: t.common.all },
                ...DEPARTMENTS.map((d) => ({ value: d.department_id, label: `${d.department_id} · ${d.department_name}` })),
              ]}
            />
            <Select
              label={t.filters.taluka}
              value={filters.taluka ?? ''}
              onChange={(v) => onChange({ taluka: v || undefined })}
              options={[{ value: '', label: t.common.all }, ...TALUKAS.map((x) => ({ value: x, label: x }))]}
            />
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-3">
            <label className="flex cursor-pointer items-center gap-2 text-sm text-zinc-700 dark:text-zinc-300">
              <input
                type="checkbox"
                checked={Boolean(filters.human_review)}
                onChange={(e) => onChange({ human_review: e.target.checked ? true : undefined })}
                className="h-4 w-4 rounded border-zinc-300 text-brand-600 focus:ring-brand-500 dark:border-zinc-600 dark:bg-zinc-800"
              />
              {t.filters.humanReviewOnly}
            </label>

            {hasAny && (
              <button
                onClick={onClear}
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
  )
}

function Select({
  label,
  value,
  onChange,
  options,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  options: { value: string; label: string }[]
}) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[11px] font-medium uppercase tracking-wide text-zinc-400">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)} className="input cursor-pointer">
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  )
}
