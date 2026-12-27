import { useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  Layers,
  MapPin,
  ChevronRight,
  ChevronDown,
  RefreshCw,
  CheckCircle2,
  Users,
  ArrowUpRight,
  AlertTriangle,
  Building2,
  Camera,
  X,
} from 'lucide-react'
import { useAuth } from '../lib/auth'
import { useReference } from '../lib/reference'
import { useToast } from '../lib/toast'
import { useAuthedQuery } from '../lib/useApi'
import { getIncidents, closeIncident } from '../lib/api'
import { useI18n } from '../i18n'
import { PageHeader, Spinner, ErrorState, EmptyState } from '../components/common'
import {
  PriorityBadge,
  SensitiveBadge,
  SlaBadge,
  Tag,
  HumanStatusBadge,
} from '../components/badges'
import { NoteModal } from '../components/Modal'
import { humanStatus } from '../lib/caseStatus'
import { categoryPriority } from '../data/reference'
import { isSlaBreached } from '../lib/format'
import type { IncidentMember, IncidentRow } from '../lib/types'

/**
 * The incident's overall SLA state is the worst of its members: a breached
 * member (if any), otherwise the soonest upcoming deadline, falling back to the
 * incident deadline.
 */
function worstSla(inc: IncidentRow): { slaDueAt: string | null; status: string } {
  const members = inc.grievances
  const breached = members.find((m) => isSlaBreached(m.sla_due_at, m.status))
  if (breached) return { slaDueAt: breached.sla_due_at, status: breached.status }
  const upcoming = members
    .filter((m) => m.sla_due_at && m.status !== 'RESOLVED' && m.status !== 'CLOSED')
    .sort((a, b) => new Date(a.sla_due_at!).getTime() - new Date(b.sla_due_at!).getTime())
  if (upcoming[0]) return { slaDueAt: upcoming[0].sla_due_at, status: upcoming[0].status }
  return { slaDueAt: inc.sla_deadline, status: inc.status }
}

export default function Incidents() {
  const { session, isReadOnly } = useAuth()
  const { catLabel, catMeta, talukaName, deptName } = useReference()
  const { t } = useI18n()
  const { showToast, logActivity } = useToast()
  const { data, loading, error, refetch } = useAuthedQuery('incidents', getIncidents)
  const [params, setParams] = useSearchParams()
  const q = (params.get('q') ?? '').trim()
  const lane = params.get('lane') ?? ''
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})
  const [closing, setClosing] = useState<IncidentRow | null>(null)

  const laneCounts = useMemo(() => {
    const all = data?.incidents ?? []
    return {
      all: all.length,
      human: all.filter((i) => i.grievances.some((m) => m.routing_lane === 'HUMAN_QUEUE')).length,
      ai: all.filter((i) => i.grievances.some((m) => m.routing_lane === 'AI_LANE')).length,
    }
  }, [data])

  const incidents = useMemo(() => {
    const all = data?.incidents ?? []
    return all.filter((inc) => {
      if (lane === 'HUMAN_QUEUE' && !inc.grievances.some((m) => m.routing_lane === 'HUMAN_QUEUE')) {
        return false
      }
      if (lane === 'AI_LANE' && !inc.grievances.some((m) => m.routing_lane === 'AI_LANE')) {
        return false
      }
      if (!q) return true
      const needle = q.toLowerCase()
      const memberMatch = inc.grievances.some((m) =>
        m.grievance_id.toLowerCase().includes(needle),
      )
      const hay = `${inc.incident_code} ${inc.category_id} ${catLabel(inc.category_id)} ${
        inc.taluka_id ?? ''
      } ${talukaName(inc.taluka_id)} ${deptName(inc.department_id)}`.toLowerCase()
      return memberMatch || hay.includes(needle)
    })
  }, [data, q, lane, catLabel, talukaName, deptName])
  const totalMembers = useMemo(
    () => incidents.reduce((s, i) => s + (i.member_count || i.grievances.length), 0),
    [incidents],
  )

  const header = (
    <PageHeader
      title={t.live.incidentQueue}
      subtitle={t.live.incidentQueueSub}
      actions={
        <button onClick={refetch} className="btn-ghost">
          <RefreshCw className="h-4 w-4" />
          {t.live.refresh}
        </button>
      }
    />
  )

  if (loading && !data) {
    return (
      <div className="space-y-5">
        {header}
        <Spinner label={t.common.loading} />
      </div>
    )
  }
  if (error && !data) {
    return (
      <div className="space-y-5">
        {header}
        <ErrorState title={t.live.errorTitle} message={error} onRetry={refetch} retryLabel={t.live.retry} />
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title={t.live.incidentQueue}
        subtitle={`${incidents.length} ${t.nav.incidents.toLowerCase()} · ${totalMembers} ${t.live.members}`}
        actions={
          <div className="flex items-center gap-2">
            {q && (
              <button
                onClick={() => setParams(new URLSearchParams(), { replace: true })}
                className="btn-ghost text-xs"
              >
                <X className="h-3.5 w-3.5" />
                {q}
              </button>
            )}
            <button onClick={refetch} className="btn-ghost">
              <RefreshCw className="h-4 w-4" />
              {t.live.refresh}
            </button>
          </div>
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        {(
          [
            { id: '', label: `All incidents (${laneCounts.all})` },
            { id: 'HUMAN_QUEUE', label: `Human Queue (${laneCounts.human})` },
            { id: 'AI_LANE', label: `AI Agent Lane (${laneCounts.ai})` },
          ] as const
        ).map((tab) => (
          <button
            key={tab.id || 'all'}
            onClick={() => {
              const next = new URLSearchParams(params)
              if (!tab.id) next.delete('lane')
              else next.set('lane', tab.id)
              setParams(next, { replace: true })
            }}
            className={`rounded-full border px-3 py-1.5 text-xs font-medium transition ${
              lane === tab.id
                ? 'border-brand-600 bg-brand-600 text-white'
                : 'border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-300'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {incidents.length === 0 ? (
        <EmptyState title={t.live.noOpenIncidents} />
      ) : (
        <div className="space-y-3">
          {incidents.map((inc) => {
            const isOpen = expanded[inc.incident_code] ?? (Boolean(q) && incidents.length <= 3)
            const meta = catMeta(inc.category_id)
            const priority = categoryPriority(inc.category_id)
            const sla = worstSla(inc)
            const breachedCount = inc.grievances.filter((m) => isSlaBreached(m.sla_due_at, m.status)).length
            const toggle = () =>
              setExpanded((p) => ({ ...p, [inc.incident_code]: !p[inc.incident_code] }))

            return (
              <div
                key={inc.incident_code}
                className="card overflow-hidden transition-shadow duration-200 hover:shadow-card-hover"
              >
                {/* Header row — toggle on the left, status + action on the right (no nested buttons) */}
                <div className="flex items-center gap-3 px-5 py-4">
                  <button
                    onClick={toggle}
                    aria-expanded={isOpen}
                    className="flex min-w-0 flex-1 items-center gap-3 rounded-lg text-left"
                  >
                    <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-brand-100 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
                      <Layers className="h-5 w-5" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-sm font-semibold text-zinc-800 dark:text-zinc-200">
                          #{inc.incident_code}
                        </span>
                        {meta?.sensitive && <SensitiveBadge />}
                        {breachedCount > 0 && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-red-50 px-2 py-0.5 text-[11px] font-medium text-red-700 dark:bg-red-500/10 dark:text-red-300">
                            <AlertTriangle className="h-3 w-3" />
                            {breachedCount} {t.analytics.slaBreaches.toLowerCase()}
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 truncate text-sm font-medium text-zinc-700 dark:text-zinc-300">
                        {catLabel(inc.category_id)}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-zinc-500">
                        <span className="flex items-center gap-1">
                          <Building2 className="h-3.5 w-3.5" />
                          {deptName(inc.department_id)}
                        </span>
                        <span className="flex items-center gap-1">
                          <MapPin className="h-3.5 w-3.5" />
                          {talukaName(inc.taluka_id)}
                        </span>
                        <span className="flex items-center gap-1">
                          <Users className="h-3.5 w-3.5" />
                          {inc.member_count} {t.live.members}
                        </span>
                      </div>
                    </div>
                  </button>

                  <div className="flex shrink-0 items-center gap-2">
                    <div className="hidden items-center gap-2 sm:flex">
                      <PriorityBadge priority={priority} />
                      <SlaBadge slaDueAt={sla.slaDueAt} status={sla.status} />
                    </div>
                    {!isReadOnly && (
                      <button
                        className="btn-primary hidden md:inline-flex"
                        onClick={() => setClosing(inc)}
                      >
                        <CheckCircle2 className="h-4 w-4" />
                        {t.live.closeIncident}
                      </button>
                    )}
                    <button
                      onClick={toggle}
                      aria-label={isOpen ? t.live.collapse : t.live.expand}
                      className="flex h-8 w-8 items-center justify-center rounded-lg text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-800"
                    >
                      {isOpen ? <ChevronDown className="h-5 w-5" /> : <ChevronRight className="h-5 w-5" />}
                    </button>
                  </div>
                </div>

                {isOpen && (
                  <div className="border-t border-zinc-200 dark:border-zinc-800">
                    <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
                      {inc.grievances.map((m: IncidentMember) => (
                        <li key={m.grievance_id}>
                          <Link
                            to={`/grievances/${m.grievance_id}`}
                            className="flex items-center gap-3 px-5 py-3 transition hover:bg-zinc-50 dark:hover:bg-zinc-800/50"
                          >
                            <div className="min-w-0 flex-1">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-mono text-xs font-semibold text-zinc-700 dark:text-zinc-300">
                                  #{m.grievance_id}
                                </span>
                                <HumanStatusBadge s={humanStatus(m)} />
                                {(m.attachment_count ?? 0) > 0 && (
                                  <span className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300">
                                    <Camera className="h-3 w-3" />
                                    {m.attachment_count}
                                  </span>
                                )}
                                {m.dispute_count > 0 && (
                                  <Tag label={`${t.live.disputes}: ${m.dispute_count}`} />
                                )}
                              </div>
                              <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-zinc-500">
                                <span>
                                  {t.live.assigned}:{' '}
                                  {m.assigned_officer ? deptName(m.assigned_officer) : t.common.unassigned}
                                </span>
                              </div>
                            </div>
                            <SlaBadge slaDueAt={m.sla_due_at} status={m.status} />
                            <ArrowUpRight className="h-4 w-4 text-zinc-400" />
                          </Link>
                        </li>
                      ))}
                    </ul>
                    {!isReadOnly && (
                      <div className="flex justify-end border-t border-zinc-200 px-5 py-3 dark:border-zinc-800">
                        <button className="btn-primary" onClick={() => setClosing(inc)}>
                          <CheckCircle2 className="h-4 w-4" />
                          {t.live.closeIncident}
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}

      {closing && session && (
        <NoteModal
          title={`${t.live.closeIncidentTitle} · #${closing.incident_code}`}
          hint={t.live.closeIncidentHint}
          label={t.live.resolution}
          placeholder={t.actions.resolutionPlaceholder}
          confirmLabel={t.live.closeIncident}
          onConfirm={async (note) => {
            const res = await closeIncident(closing.incident_code, note, session.token)
            showToast(
              `#${closing.incident_code}: ${res.closed.length} awaiting confirmation, ${res.skipped.length} skipped`,
            )
            logActivity({
              action: 'incident.close',
              target: closing.incident_code,
              detail: `Sent ${res.closed.length} for confirmation, skipped ${res.skipped.length}`,
              officer: session.username,
            })
            refetch()
          }}
          onClose={() => setClosing(null)}
        />
      )}
    </div>
  )
}
