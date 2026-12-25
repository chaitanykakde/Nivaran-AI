import { useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  Building2,
  MapPin,
  CalendarClock,
  UserCheck,
  CheckCircle2,
  UserPlus,
  RotateCcw,
  Lock,
  Bot,
  UserCog,
  Sparkles,
  Link2,
  Loader2,
  ShieldAlert,
} from 'lucide-react'
import { useAuth } from '../lib/auth'
import { useReference } from '../lib/reference'
import { useToast } from '../lib/toast'
import { useAuthedQuery } from '../lib/useApi'
import { getCaseDetail, resolveGrievance, assignGrievance, reopenGrievance } from '../lib/api'
import { useI18n } from '../i18n'
import { PageHeader, Spinner, ErrorState, EmptyState } from '../components/common'
import {
  StatusBadge,
  PriorityBadge,
  SensitiveBadge,
  IdentityHiddenBadge,
  SlaBadge,
  Tag,
  ContextHealthBadge,
  prettify,
} from '../components/badges'
import { ModalShell, NoteModal } from '../components/Modal'
import { categoryPriority } from '../data/reference'
import { formatDateTime } from '../lib/format'

function Section({ title, hint, children }: { title: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="card p-5">
      <div className="mb-4">
        <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">{title}</h3>
        {hint && <p className="text-xs text-zinc-500">{hint}</p>}
      </div>
      {children}
    </div>
  )
}

function MetaRow({ icon: Icon, label, value }: { icon: typeof MapPin; label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-start gap-3 py-2">
      <Icon className="mt-0.5 h-4 w-4 shrink-0 text-zinc-400" />
      <div className="min-w-0 flex-1">
        <div className="text-[11px] font-medium uppercase tracking-wide text-zinc-400">{label}</div>
        <div className="truncate text-sm text-zinc-700 dark:text-zinc-300">{value}</div>
      </div>
    </div>
  )
}

export default function CaseDetail() {
  const { id = '' } = useParams()
  const { session, isReadOnly } = useAuth()
  const { catLabel, catMeta, deptName, talukaName, departments } = useReference()
  const { t } = useI18n()
  const { showToast, logActivity } = useToast()
  const navigate = useNavigate()
  const { data: g, loading, error, refetch } = useAuthedQuery(`case:${id}`, (tok) => getCaseDetail(id, tok))

  const [modal, setModal] = useState<'resolve' | 'assign' | null>(null)
  const [assignDept, setAssignDept] = useState('')
  const [assignBusy, setAssignBusy] = useState(false)
  const [assignErr, setAssignErr] = useState<string | null>(null)
  const [reopenBusy, setReopenBusy] = useState(false)

  // The "next" department to route to: the grievance's responsible department,
  // falling back to the category's default owning department.
  const suggestedDeptId = g ? g.department_id ?? catMeta(g.category_id)?.department_id ?? '' : ''

  const openAssign = () => {
    setAssignDept(suggestedDeptId)
    setAssignErr(null)
    setModal('assign')
  }

  const back = (
    <button onClick={() => navigate(-1)} className="btn-ghost w-fit">
      <ArrowLeft className="h-4 w-4" />
      {t.common.back}
    </button>
  )

  if (loading && !g) {
    return (
      <div className="space-y-5">
        {back}
        <Spinner label={t.common.loading} />
      </div>
    )
  }
  if (error && !g) {
    return (
      <div className="space-y-5">
        {back}
        <ErrorState title={t.live.errorTitle} message={error} onRetry={refetch} retryLabel={t.live.retry} />
      </div>
    )
  }
  if (!g) {
    return (
      <div className="space-y-5">
        {back}
        <EmptyState title={t.common.noResults} />
      </div>
    )
  }

  const terminal = g.status === 'RESOLVED' || g.status === 'CLOSED'
  const canResolve = !isReadOnly && !terminal && !g.locked
  const canAssign = !isReadOnly && !terminal
  const canReopen = !isReadOnly && g.status === 'DISPUTED'
  const priority = categoryPriority(g.category_id)

  const doReopen = async () => {
    if (!session) return
    setReopenBusy(true)
    try {
      await reopenGrievance(g.grievance_id, session.token)
      showToast(`#${g.grievance_id} reopened → IN_REVIEW`)
      logActivity({ action: 'officer.reopen', target: g.grievance_id, detail: 'DISPUTED → IN_REVIEW', officer: session.username })
      refetch()
    } catch (e) {
      showToast(e instanceof Error ? e.message : 'Reopen failed', 'error')
    } finally {
      setReopenBusy(false)
    }
  }

  const doAssign = async () => {
    if (!session || !assignDept) return
    setAssignBusy(true)
    setAssignErr(null)
    try {
      // The live endpoint stores a single assignee string; we route to the
      // selected department by passing its id through that field (transport
      // unchanged). The UI resolves the id back to the department name.
      const res = await assignGrievance(g.grievance_id, assignDept, session.token)
      const label = deptName(res.assigned_officer)
      showToast(`#${g.grievance_id} → ${label}`)
      logActivity({ action: 'officer.assign', target: g.grievance_id, detail: `Routed to ${label}`, officer: session.username })
      setModal(null)
      refetch()
    } catch (e) {
      setAssignErr(e instanceof Error ? e.message : 'Assign failed')
    } finally {
      setAssignBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      {back}

      <PageHeader
        title={`#${g.grievance_id}`}
        subtitle={`${catLabel(g.category_id)} · ${talukaName(g.taluka_id)}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {g.sensitive && <SensitiveBadge />}
            {g.identity_hiding && <IdentityHiddenBadge />}
            <PriorityBadge priority={priority} />
            <StatusBadge status={g.status} />
          </div>
        }
      />

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Left column */}
        <div className="space-y-5 lg:col-span-2">
          <Section title={t.live.complaint}>
            <p className="whitespace-pre-wrap text-sm leading-relaxed text-zinc-700 dark:text-zinc-300">
              {g.complaint_text || t.common.na}
            </p>
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-zinc-100 pt-4 text-xs dark:border-zinc-800">
              {g.routing_lane && <Tag label={`${t.live.lane}: ${g.routing_lane}`} />}
              {g.reason_code && <Tag label={`${t.live.reasonCode}: ${g.reason_code}`} />}
              <ContextHealthBadge value={g.context_health} />
              {g.rag_badge && (
                <span className="chip bg-brand-50 text-brand-700 ring-brand-200 dark:bg-brand-500/10 dark:text-brand-300 dark:ring-brand-500/25">
                  <Sparkles className="h-3 w-3" />
                  {prettify(g.rag_badge)}
                </span>
              )}
            </div>
          </Section>

          {(g.resolution_text || terminal) && (
            <Section title={t.live.resolution}>
              <p className="text-sm leading-relaxed text-zinc-700 dark:text-zinc-300">
                {g.resolution_text || t.live.noResolution}
              </p>
            </Section>
          )}

          {g.draft_note && (
            <Section title={t.live.draftNote}>
              <div className="flex items-start gap-2 rounded-lg border border-zinc-200 bg-zinc-50 p-3 text-sm text-zinc-600 dark:border-zinc-800 dark:bg-zinc-900/60 dark:text-zinc-400">
                <Bot className="mt-0.5 h-4 w-4 shrink-0 text-zinc-400" />
                <span>{g.draft_note}</span>
              </div>
            </Section>
          )}

          {/* Actions */}
          <div className="card p-5">
            <h3 className="mb-3 text-sm font-semibold text-zinc-900 dark:text-zinc-100">{t.detail.actionsTitle}</h3>
            {isReadOnly ? (
              <div className="flex items-start gap-2 rounded-lg border border-brand-200 bg-brand-50 p-3 text-xs text-brand-700 dark:border-brand-500/30 dark:bg-brand-500/10 dark:text-brand-300">
                <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                <span>{t.live.readOnlyNote}</span>
              </div>
            ) : (
              <>
                {g.locked && (
                  <div className="mb-3 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-700 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300">
                    <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>{t.live.lockedHint}</span>
                  </div>
                )}
                <div className="flex flex-wrap gap-2">
                  <button className="btn-primary" disabled={!canResolve} onClick={() => setModal('resolve')}>
                    <CheckCircle2 className="h-4 w-4" />
                    {t.actions.resolve}
                  </button>
                  <button className="btn-ghost" disabled={!canAssign} onClick={openAssign}>
                    <UserPlus className="h-4 w-4" />
                    {t.actions.assign}
                  </button>
                  <button className="btn-ghost" disabled={!canReopen || reopenBusy} onClick={doReopen}>
                    {reopenBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <RotateCcw className="h-4 w-4" />}
                    {t.actions.reopen}
                  </button>
                </div>
              </>
            )}
          </div>

          {/* Audit */}
          <Section title={t.detail.auditTrail}>
            {g.audit.length === 0 ? (
              <p className="py-2 text-sm text-zinc-500">{t.detail.noAudit}</p>
            ) : (
              <ol className="relative space-y-5 pl-2">
                {g.audit
                  .slice()
                  .reverse()
                  .map((e, i, arr) => {
                    const isAi = e.actor_type !== 'HUMAN_OFFICER'
                    return (
                      <li key={`${e.action}-${i}`} className="relative flex gap-3">
                        {i !== arr.length - 1 && (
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
                            {e.reason_code && <Tag label={e.reason_code} />}
                          </div>
                          <div className="mt-0.5 text-xs text-zinc-500">
                            {e.actor} · {formatDateTime(e.created_at)}
                          </div>
                        </div>
                      </li>
                    )
                  })}
              </ol>
            )}
          </Section>
        </div>

        {/* Right column */}
        <div className="space-y-5">
          <Section title={t.detail.caseDetail}>
            <div className="divide-y divide-zinc-100 dark:divide-zinc-800">
              <MetaRow icon={Building2} label={t.detail.department} value={deptName(g.department_id)} />
              <MetaRow icon={MapPin} label={t.detail.locality} value={talukaName(g.taluka_id)} />
              <MetaRow
                icon={UserCheck}
                label={t.detail.assignedOfficer}
                value={
                  g.assigned_officer ? (
                    deptName(g.assigned_officer)
                  ) : (
                    <span className="text-zinc-400">{t.common.unassigned}</span>
                  )
                }
              />
              <MetaRow icon={CalendarClock} label={t.detail.slaDue} value={<SlaBadge slaDueAt={g.sla_due_at} status={g.status} />} />
              {g.identity_hiding && g.anon_relay_token && (
                <MetaRow icon={Lock} label={t.live.anonToken} value={<span className="font-mono text-xs">{g.anon_relay_token}</span>} />
              )}
            </div>
          </Section>

          {g.incident_links.length > 0 && (
            <Section title={t.live.incidentLinks}>
              <ul className="space-y-2">
                {g.incident_links.map((l, i) => (
                  <li
                    key={i}
                    className="rounded-lg border border-zinc-200 p-3 text-xs dark:border-zinc-800"
                  >
                    <div className="flex items-center gap-2 font-medium text-zinc-700 dark:text-zinc-300">
                      <Link2 className="h-3.5 w-3.5 text-zinc-400" />
                      {prettify(l.link_type)}
                    </div>
                    <div className="mt-1 font-mono text-[11px] text-zinc-500">
                      {l.src_incident_code} → {l.dst_incident_code}
                    </div>
                    {l.confidence_score != null && (
                      <div className="mt-1 text-[11px] text-zinc-400">
                        {Math.round(l.confidence_score * 100)}% {t.live.confidence}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </Section>
          )}

          <Section title={t.detail.precedents} hint={t.detail.precedentsHint}>
            {g.precedents.length === 0 ? (
              <p className="py-2 text-sm text-zinc-500">{t.detail.noPrecedents}</p>
            ) : (
              <ul className="space-y-3">
                {g.precedents.map((p) => (
                  <li key={p.grievance_id} className="rounded-lg border border-zinc-200 p-3 dark:border-zinc-800">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-semibold text-zinc-600 dark:text-zinc-400">
                        #{p.grievance_id}
                      </span>
                      <span className="text-[11px] text-zinc-400">{catLabel(p.category_id)}</span>
                    </div>
                    {p.resolution_text && (
                      <p className="mt-2 text-xs italic text-zinc-500">{p.resolution_text}</p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Section>
        </div>
      </div>

      {modal === 'resolve' && session && (
        <NoteModal
          title={`${t.actions.resolveTitle} · #${g.grievance_id}`}
          label={t.actions.resolutionNote}
          hint={g.sensitive || g.identity_hiding ? t.actions.lockedNote : undefined}
          placeholder={t.actions.resolutionPlaceholder}
          minLength={3}
          confirmLabel={t.actions.resolve}
          onConfirm={async (note) => {
            await resolveGrievance(g.grievance_id, note, session.token)
            showToast(`#${g.grievance_id} marked RESOLVED`)
            logActivity({ action: 'officer.resolve', target: g.grievance_id, detail: note, officer: session.username })
            refetch()
          }}
          onClose={() => setModal(null)}
        />
      )}

      {modal === 'assign' && session && (
        <ModalShell title={`${t.actions.assignTitle} · #${g.grievance_id}`} onClose={() => setModal(null)}>
          <label className="mb-1 block text-xs font-medium text-zinc-500">{t.detail.department}</label>
          <div className="relative mb-2">
            <Building2 className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-400" />
            <select
              value={assignDept}
              onChange={(e) => setAssignDept(e.target.value)}
              className="input w-full cursor-pointer pl-9 pr-8"
              autoFocus
            >
              {!assignDept && <option value="">{t.actions.selectOfficer}</option>}
              {departments.map((d) => (
                <option key={d.department_id} value={d.department_id}>
                  {d.department_name} · {d.department_id}
                </option>
              ))}
            </select>
          </div>
          {assignDept && assignDept === suggestedDeptId && (
            <p className="mb-3 flex items-center gap-1.5 text-[11px] text-zinc-400">
              <Sparkles className="h-3 w-3 text-brand-500" />
              {t.live.suggested}: {deptName(suggestedDeptId)}
            </p>
          )}
          {assignErr && (
            <p className="mb-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
              {assignErr}
            </p>
          )}
          <div className="mt-3 flex justify-end gap-2">
            <button className="btn-ghost" onClick={() => setModal(null)} disabled={assignBusy}>
              {t.actions.cancel}
            </button>
            <button className="btn-primary" onClick={doAssign} disabled={assignBusy || !assignDept}>
              {assignBusy && <Loader2 className="h-4 w-4 animate-spin" />}
              {t.actions.assign}
            </button>
          </div>
        </ModalShell>
      )}
    </div>
  )
}
