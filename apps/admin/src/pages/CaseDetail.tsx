import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  ArrowLeft,
  MapPin,
  Building2,
  ShieldCheck,
  CalendarClock,
  Layers,
  ExternalLink,
  Lock,
  UserCheck,
  AlertTriangle,
} from 'lucide-react'
import { useStore } from '../lib/store'
import { useI18n } from '../i18n'
import { PageHeader, EmptyState } from '../components/common'
import { StatusBadge, PriorityBadge, HumanReviewBadge, SensitiveBadge } from '../components/badges'
import { ActionBar } from '../components/ActionBar'
import { AuditTimeline } from '../components/AuditTimeline'
import { Precedents } from '../components/Precedents'
import { displayIdentity, formatDateTime, isSlaBreached } from '../lib/format'

function Section({
  title,
  hint,
  children,
}: {
  title: string
  hint?: string
  children: React.ReactNode
}) {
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
  const { getGrievance } = useStore()
  const { t, privacyLabel } = useI18n()
  const navigate = useNavigate()
  const g = getGrievance(id)

  if (!g) {
    return (
      <div className="space-y-5">
        <button onClick={() => navigate(-1)} className="btn-ghost w-fit">
          <ArrowLeft className="h-4 w-4" />
          {t.common.back}
        </button>
        <EmptyState title={t.common.noResults} />
      </div>
    )
  }

  const breached = isSlaBreached(g)

  return (
    <div className="space-y-5">
      <button onClick={() => navigate(-1)} className="btn-ghost w-fit">
        <ArrowLeft className="h-4 w-4" />
        {t.common.back}
      </button>

      <PageHeader
        title={`#${g.grievance_id}`}
        subtitle={`${g.category_label} · ${g.broad_location_taluka}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {g.sensitive && <SensitiveBadge />}
            {g.human_review && <HumanReviewBadge />}
            <PriorityBadge priority={g.priority} />
            <StatusBadge status={g.status} />
          </div>
        }
      />

      {breached && (
        <div className="flex items-center gap-2 rounded-lg border border-orange-200 bg-orange-50 px-4 py-2.5 text-sm text-orange-800 dark:border-orange-500/30 dark:bg-orange-500/10 dark:text-orange-300">
          <AlertTriangle className="h-4 w-4" />
          {t.detail.slaBreached} — {t.detail.slaDue}: {g.sla_due_at ? formatDateTime(g.sla_due_at) : t.common.na}
        </div>
      )}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Left column: summary, actions, audit */}
        <div className="space-y-5 lg:col-span-2">
          <Section title={t.detail.summary}>
            <p className="text-sm leading-relaxed text-zinc-700 dark:text-zinc-300">{g.scrubbed_summary}</p>
            <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-zinc-100 pt-4 text-xs dark:border-zinc-800">
              <span className="flex items-center gap-1 rounded-md bg-zinc-100 px-2 py-1 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400">
                <Lock className="h-3 w-3" />
                {displayIdentity(g)}
              </span>
              <span className="text-zinc-400">·</span>
              <span className="text-zinc-500">
                {t.detail.privacyMode}: {privacyLabel(g.privacy_mode)}
              </span>
              {g.langfuse_trace_url && (
                <a
                  href={g.langfuse_trace_url}
                  target="_blank"
                  rel="noreferrer"
                  className="ml-auto flex items-center gap-1 text-brand-600 hover:underline dark:text-brand-400"
                >
                  {t.detail.traceLink}
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </div>
          </Section>

          <ActionBar g={g} />

          <Section title={t.detail.auditTrail}>
            <AuditTimeline entries={g.audit} />
          </Section>
        </div>

        {/* Right column: meta, incident, precedents */}
        <div className="space-y-5">
          <Section title={t.detail.caseDetail}>
            <div className="divide-y divide-zinc-100 dark:divide-zinc-800">
              <MetaRow icon={Building2} label={t.detail.department} value={g.department_name} />
              <MetaRow icon={MapPin} label={t.detail.locality} value={g.broad_location_locality ?? g.broad_location_taluka} />
              <MetaRow
                icon={UserCheck}
                label={t.detail.assignedOfficer}
                value={g.assigned_officer ?? <span className="text-zinc-400">{t.common.unassigned}</span>}
              />
              <MetaRow icon={ShieldCheck} label={t.detail.privacyMode} value={privacyLabel(g.privacy_mode)} />
              <MetaRow
                icon={CalendarClock}
                label={t.detail.slaDue}
                value={
                  g.sla_due_at ? (
                    <span className={breached ? 'text-orange-600 dark:text-orange-400' : ''}>
                      {formatDateTime(g.sla_due_at)}
                    </span>
                  ) : (
                    t.common.na
                  )
                }
              />
              <MetaRow icon={CalendarClock} label={t.detail.submittedAt} value={formatDateTime(g.submitted_at)} />
              <MetaRow icon={CalendarClock} label={t.detail.updatedAt} value={formatDateTime(g.updated_at)} />
            </div>

            {g.incident_id && (
              <Link
                to={`/incidents/${g.incident_id}`}
                className="mt-4 flex items-center gap-2 rounded-lg border border-brand-200 bg-brand-50 px-3 py-2.5 text-sm font-medium text-brand-700 transition hover:bg-brand-100 dark:border-brand-500/30 dark:bg-brand-500/10 dark:text-brand-300"
              >
                <Layers className="h-4 w-4" />
                {t.detail.partOfIncident}: {g.incident_id}
                <ExternalLink className="ml-auto h-3.5 w-3.5" />
              </Link>
            )}
          </Section>

          <Section title={t.detail.precedents} hint={t.detail.precedentsHint}>
            <Precedents items={g.precedents} />
          </Section>
        </div>
      </div>
    </div>
  )
}
