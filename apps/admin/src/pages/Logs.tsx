import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Bot, ChevronDown, ChevronRight, Download, Layers, Lock, UserCog } from 'lucide-react'
import { useAuth } from '../lib/auth'
import { downloadAuditCsv, getAuditGroups } from '../lib/api'
import { auditLabel, humanStatus } from '../lib/caseStatus'
import { useReference } from '../lib/reference'
import { LIST_PAGE_SIZE, usePagedList } from '../lib/usePagedList'
import LoadMore from '../components/LoadMore'
import { useToast } from '../lib/toast'
import { useI18n } from '../i18n'
import { PageHeader, EmptyState, ErrorState, Spinner } from '../components/common'
import { HumanStatusBadge } from '../components/badges'
import { formatDateTime, timeAgo } from '../lib/format'
import type { AuditCase, AuditGroup } from '../lib/types'

type Actor = 'all' | 'ai' | 'officer'

const isPerson = (actorType: string | null) => /officer|human|citizen/i.test(actorType ?? '')

// One entry per incident. Its cases, and each case's steps, open inside it.
export default function Logs() {
  const { showToast } = useToast()
  const { session } = useAuth()
  const { t } = useI18n()
  const [exporting, setExporting] = useState(false)
  const [actor, setActor] = useState<Actor>('all')
  const [open, setOpen] = useState<Record<string, boolean>>({})
  const paged = usePagedList(`audit:${actor}`, async (token, offset) => {
    const result = await getAuditGroups(token, new URLSearchParams({
      actor, limit: String(LIST_PAGE_SIZE), offset: String(offset),
    }))
    return { rows: result.groups, total: result.total, meta: undefined }
  }, row => row.key)
  const { rows: groups, loading, error, refresh: refetch } = paged

  const exportCsv = async () => {
    if (!session) return
    setExporting(true)
    try {
      const truncated = await downloadAuditCsv(30, session.token)
      showToast(truncated ? 'Exported the most recent 20,000 audit events' : 'Audit trail exported')
    } catch (e) {
      showToast(e instanceof Error ? e.message : 'Export failed', 'error')
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.nav.logs}
        subtitle="One entry per incident. Open it to see each grievance and every step taken."
        actions={
          <button onClick={exportCsv} disabled={exporting} className="btn-ghost">
            <Download className="h-4 w-4" />
            Export audit trail (30 days)
          </button>
        }
      />

      <div className="flex items-center gap-3">
        <select
          aria-label={t.logs.actorAll}
          value={actor}
          onChange={(e) => setActor(e.target.value as Actor)}
          className="input w-auto"
        >
          <option value="all">{t.logs.actorAll}</option>
          <option value="ai">{t.logs.actorAi}</option>
          <option value="officer">{t.logs.actorOfficer}</option>
        </select>
        <span className="text-xs text-zinc-500">
          {paged.total ?? 0} {t.nav.incidents.toLowerCase()}
        </span>
      </div>

      {error && !groups.length ? (
        <ErrorState title={error} onRetry={refetch} />
      ) : loading && !groups.length ? (
        <Spinner label={t.logs.title} />
      ) : groups.length === 0 ? (
        <EmptyState title={t.logs.noResults} />
      ) : (
        <ul className="space-y-3">
          {groups.map((g) => (
            <GroupCard
              key={g.key}
              group={g}
              open={!!open[g.key]}
              onToggle={() => setOpen((p) => ({ ...p, [g.key]: !p[g.key] }))}
            />
          ))}
        </ul>
      )}
      <LoadMore shown={groups.length} total={paged.total} loading={loading} more={paged.more} error={groups.length ? error : undefined}/>
    </div>
  )
}

function GroupCard({ group, open, onToggle }: { group: AuditGroup; open: boolean; onToggle: () => void }) {
  const { catLabel, deptName, talukaName } = useReference()
  const first = group.cases[0]
  const steps = group.cases.reduce((n, c) => n + c.events.length, 0)
  const latest = group.cases
    .map((c) => c.events[c.events.length - 1])
    .reduce((a, b) => ((b.created_at ?? '') > (a.created_at ?? '') ? b : a))
  const Chevron = open ? ChevronDown : ChevronRight
  return (
    <li className="card overflow-hidden">
      <button onClick={onToggle} aria-expanded={open} className="flex w-full items-center gap-3 px-5 py-4 text-left">
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-100 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
          {group.incident_code ? <Layers className="h-5 w-5" /> : <Lock className="h-5 w-5" />}
        </span>
        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm font-semibold text-zinc-800 dark:text-zinc-200">#{group.key}</span>
            {group.cases.length === 1 && group.incident_code && (
              <span className="font-mono text-xs text-zinc-500">#{first.grievance_id}</span>
            )}
            {group.cases.length === 1 && <HumanStatusBadge s={humanStatus(first)} />}
          </span>
          <span className="mt-0.5 block truncate text-sm text-zinc-700 dark:text-zinc-300">
            {catLabel(first.category_id)} · {deptName(first.department_id)} · {talukaName(first.taluka_id)}
          </span>
          <span className="mt-0.5 block text-xs text-zinc-500">
            Latest: {auditLabel(latest.action)}
            {latest.created_at ? ` · ${timeAgo(latest.created_at)}` : ''}
          </span>
        </span>
        <span className="shrink-0 text-right text-xs text-zinc-500">
          {group.cases.length} {group.cases.length === 1 ? 'grievance' : 'grievances'}
          <br />
          {steps} {steps === 1 ? 'step' : 'steps'}
        </span>
        <Chevron className="h-5 w-5 shrink-0 text-zinc-400" />
      </button>
      {open && (
        <div className="divide-y divide-zinc-100 border-t border-zinc-200 dark:divide-zinc-800 dark:border-zinc-800">
          {group.cases.map((c) => (
            <CaseSteps key={c.grievance_id} item={c} />
          ))}
        </div>
      )}
    </li>
  )
}

function CaseSteps({ item }: { item: AuditCase }) {
  return (
    <div className="px-5 py-4">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Link
          to={`/grievances/${item.grievance_id}`}
          className="font-mono text-xs font-semibold text-brand-600 hover:underline dark:text-brand-400"
        >
          #{item.grievance_id}
        </Link>
        <HumanStatusBadge s={humanStatus(item)} />
      </div>
      <ol className="space-y-2.5 border-l border-zinc-200 pl-4 dark:border-zinc-700">
        {item.events.map((e, i) => {
          const Icon = isPerson(e.actor_type) ? UserCog : Bot
          return (
            <li key={i} className="flex items-start gap-2.5">
              <Icon className="mt-0.5 h-4 w-4 shrink-0 text-zinc-400" />
              <div className="min-w-0 flex-1">
                <div className="text-sm text-zinc-700 dark:text-zinc-300">{auditLabel(e.action)}</div>
                <div className="text-[11px] text-zinc-500">
                  {isPerson(e.actor_type) ? e.actor : 'AI system'}
                  {e.created_at ? ` · ${formatDateTime(e.created_at)}` : ''}
                </div>
              </div>
            </li>
          )
        })}
      </ol>
    </div>
  )
}
