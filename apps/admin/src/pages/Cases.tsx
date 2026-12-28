import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ChevronRight, Lock, Search } from 'lucide-react'
import clsx from 'clsx'
import { getCases } from '../lib/api'
import { useAuth } from '../lib/auth'
import { humanStatus } from '../lib/caseStatus'
import { useReference } from '../lib/reference'
import { useAuthedQuery } from '../lib/useApi'
import { useI18n } from '../i18n'
import { PageHeader, EmptyState, ErrorState, Spinner } from '../components/common'
import { HumanStatusBadge } from '../components/badges'
import { formatDateTime } from '../lib/format'

const PAGE = 50
const VIEWS = [
  { id: 'all', label: 'All cases' },
  { id: 'open', label: 'Open' },
  { id: 'closed', label: 'Resolved and closed' },
]

// Every case, including finished ones. Each row opens the full record.
export default function Cases() {
  const { t, statusLabel } = useI18n()
  const { session, isSuperAdmin } = useAuth()
  const central = isSuperAdmin || session?.role === "RESOLVING_OFFICER"
  const { catLabel, deptName, talukaName, departments, categories, talukas } = useReference()
  const [params, setParams] = useSearchParams()
  const handling = params.get('handling') ?? ''
  const atRisk = params.get('sla_at_risk') === 'true'
  const view = params.get('view') ?? 'all'
  const q = params.get('q') ?? ''
  const department = params.get('department_id') ?? ''
  const page = Math.max(0, Number(params.get('page') ?? 0) || 0)
  const [debouncedSearch, setDebouncedSearch] = useState(q)

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key !== 'page') next.delete('page')
    setParams(next, { replace: true })
  }
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSearch(q), 350)
    return () => clearTimeout(timer)
  }, [q])

  const query = new URLSearchParams({ view, limit: String(PAGE), offset: String(page * PAGE) })
  if (debouncedSearch) query.set('q', debouncedSearch)
  if (central && handling) query.set('handling', handling)
  if (atRisk) query.set('sla_at_risk', 'true')
  if (department) query.set('department_id', department)
  for (const key of ['taluka_id', 'category_id', 'status']) {
    const value = params.get(key)
    if (value) query.set(key, value)
  }
  const { data, loading, error, refetch } = useAuthedQuery(`cases:${query}`, (tok) => getCases(query.toString(), tok))
  const total = data?.total ?? 0

  return (
    <div className="space-y-5">
      <PageHeader title={t.nav.cases} subtitle="Open, resolved and past cases. Select one to see its status and the actions taken." />

      {central && (
        <div className="flex flex-wrap gap-2" aria-label="Case handling">
          {[
            { value: '', label: 'All handling paths' },
            { value: 'human', label: 'Human review' },
            { value: 'ai', label: 'Nivaran AI activity' },
            { value: 'assigned', label: 'With departments' },
          ].map(({ value, label }) => (
            <button key={value} type="button" className={handling === value ? 'btn-primary' : 'btn-ghost'}
              aria-pressed={handling === value} onClick={() => set('handling', value)}>
              {label}
            </button>
          ))}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        {VIEWS.map((v) => (
          <button
            key={v.id}
            onClick={() => set('view', v.id === 'all' ? '' : v.id)}
            aria-pressed={view === v.id}
            className={clsx(
              'rounded-full border px-3 py-1.5 text-xs font-medium transition',
              view === v.id
                ? 'border-brand-600 bg-brand-600 text-white'
                : 'border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-300',
            )}
          >
            {v.label}
          </button>
        ))}
        <button type="button" className={atRisk ? 'btn-primary' : 'btn-ghost'} aria-pressed={atRisk}
          onClick={() => set('sla_at_risk', atRisk ? '' : 'true')}>
          SLA at risk
        </button>
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
          <input
            value={q}
            onChange={(e) => set('q', e.target.value)}
            maxLength={80}
            placeholder="Search #GRV, #INC or words in the complaint"
            aria-label="Search cases"
            className="input w-full pl-9"
          />
        </div>
        <select
          aria-label={t.filters.department}
          value={department}
          onChange={(e) => set('department_id', e.target.value)}
          className="input w-auto max-w-[220px]"
        >
          <option value="">All departments</option>
          {departments.map((d) => (
            <option key={d.department_id} value={d.department_id}>
              {d.department_name}
            </option>
          ))}
        </select>
        <select aria-label={t.filters.category} value={params.get('category_id') ?? ''} onChange={e => set('category_id', e.target.value)} className="input w-auto max-w-[220px]">
          <option value="">All categories</option>
          {categories.map(category => <option key={category.category_id} value={category.category_id}>{category.label}</option>)}
        </select>
        <select aria-label={t.filters.taluka} value={params.get('taluka_id') ?? ''} onChange={e => set('taluka_id', e.target.value)} className="input w-auto max-w-[160px]">
          <option value="">All talukas</option>
          {talukas.map(taluka => <option key={taluka.taluka_id} value={taluka.taluka_id}>{taluka.taluka_name}</option>)}
        </select>
        <select aria-label={t.filters.status} value={params.get('status') ?? ''} onChange={e => set('status', e.target.value)} className="input w-auto max-w-[200px]">
          <option value="">Any status</option>
          {(['SUBMITTED','IN_REVIEW','WAITING_ON_DEPT','RESOLVED_PENDING_ACK','DISPUTED','REOPENED','RESOLVED','CLOSED'] as const).map(status => <option key={status} value={status}>{statusLabel(status)}</option>)}
        </select>
        {params.size > 0 && <button type="button" className="btn-ghost" onClick={() => {
          setDebouncedSearch('')
          setParams(new URLSearchParams(), { replace: true })
        }}>Clear filters</button>}

      </div>

      {error && !data ? (
        <ErrorState title={error} onRetry={refetch} />
      ) : loading && !data ? (
        <Spinner label={t.common.loading} />
      ) : !data?.cases.length ? (
        <EmptyState title={t.common.noResults} />
      ) : (
        <ul className="card divide-y divide-zinc-100 overflow-hidden dark:divide-zinc-800">
          {data.cases.map((c) => (
            <li key={c.grievance_id}>
              <Link
                to={`/grievances/${c.grievance_id}`}
                className="flex items-center gap-4 px-5 py-4 transition hover:bg-zinc-50 dark:hover:bg-zinc-800/50"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    {(c.sensitive || c.identity_hiding) && <Lock className="h-3 w-3 text-red-500" />}
                    <span className="font-mono text-xs font-semibold text-zinc-800 dark:text-zinc-200">
                      #{c.grievance_id}
                    </span>
                    <HumanStatusBadge s={humanStatus(c)} />
                    {c.sla_at_risk && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">SLA at risk</span>}
                    {c.is_historical && (
                      <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">
                        Past record
                      </span>
                    )}
                  </div>
                  <div className="mt-1 truncate text-sm text-zinc-700 dark:text-zinc-300">
                    {c.summary || catLabel(c.category_id)}
                  </div>
                  <div className="mt-0.5 truncate text-xs text-zinc-500">
                    {catLabel(c.category_id)} · {deptName(c.responsible_department_id)} · {talukaName(c.taluka_id)}
                  </div>
                  {c.resolution_text && (
                    <div className="mt-1 truncate text-xs text-emerald-700 dark:text-emerald-400">
                      Action taken: {c.resolution_text}
                    </div>
                  )}
                </div>
                <div className="hidden shrink-0 text-right text-[11px] text-zinc-500 sm:block">
                  {c.submitted_at && <div>Submitted {formatDateTime(c.submitted_at)}</div>}
                  {c.resolved_at && <div>Resolved {formatDateTime(c.resolved_at)}</div>}
                  {c.sla_due_at && !c.is_historical && !['RESOLVED','RESOLVED_PENDING_ACK','CLOSED'].includes(c.status) && (
                    <div className="font-medium">SLA due {formatDateTime(c.sla_due_at)}</div>
                  )}
                </div>
                <ChevronRight className="h-4 w-4 shrink-0 text-zinc-400" />
              </Link>
            </li>
          ))}
        </ul>
      )}

      {total > PAGE && (
        <div className="flex items-center justify-between text-xs text-zinc-500">
          <button className="btn-ghost" disabled={page === 0} onClick={() => set('page', String(page - 1))}>
            Previous
          </button>
          {page * PAGE + 1}–{Math.min(total, (page + 1) * PAGE)} of {total}
          <button className="btn-ghost" disabled={(page + 1) * PAGE >= total} onClick={() => set('page', String(page + 1))}>
            Next
          </button>
        </div>
      )}
    </div>
  )
}
