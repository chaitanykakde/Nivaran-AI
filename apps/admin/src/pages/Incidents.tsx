import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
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
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})
  const [closing, setClosing] = useState<IncidentRow | null>(null)

  const incidents = data?.incidents ?? []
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
          <button onClick={refetch} className="btn-ghost">
            <RefreshCw className="h-4 w-4" />
            {t.live.refresh}
          </button>
        }
      />

      {incidents.length === 0 ? (
        <EmptyState title={t.live.noOpenIncidents} />
      ) : (
        <div className="space-y-3">
          {incidents.map((inc) => {
            const isOpen = expanded[inc.incident_code]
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
              `#${closing.incident_code}: ${res.closed.length} closed, ${res.skipped.length} skipped`,
            )
            logActivity({
              action: 'incident.close',
              target: closing.incident_code,
              detail: `Closed ${res.closed.length}, skipped ${res.skipped.length}`,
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
