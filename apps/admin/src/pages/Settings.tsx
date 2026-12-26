import { KeyRound, ShieldCheck, Database, Server, User, Building2, Map, LogOut } from 'lucide-react'
import { useI18n } from '../i18n'
import { PageHeader } from '../components/common'
import { useAuth } from '../lib/auth'
import { useReference } from '../lib/reference'
import { API_BASE } from '../lib/config'

export default function Settings() {
  const { t } = useI18n()
  const { session, isSuperAdmin, isReadOnly, logout } = useAuth()
  const { deptName, talukaName } = useReference()

  return (
    <div className="space-y-5">
      <PageHeader title={t.settings.title} subtitle={t.settings.subtitle} />

      <div className="card p-5">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-100 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div className="min-w-0 flex-1">
            <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
              {t.live.signedInAs} {session?.username}
            </h3>
            <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
              {isSuperAdmin ? `${t.live.superAdmin}${isReadOnly ? ` · ${t.live.readOnly}` : ''}` : t.live.officer}
            </p>
          </div>
          <button onClick={logout} className="btn-ghost shrink-0">
            <LogOut className="h-4 w-4" />
            {t.live.logout}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <InfoCard icon={User} title={t.live.signedInAs} value={session?.username ?? '—'} tone="violet" />
        <InfoCard
          icon={ShieldCheck}
          title={t.live.role}
          value={isSuperAdmin ? `${t.live.superAdmin}${isReadOnly ? ` (${t.live.readOnly})` : ''}` : t.live.officer}
          tone="emerald"
        />
        <InfoCard
          icon={Building2}
          title={t.live.department}
          value={session?.department_id ? deptName(session.department_id) : t.analytics.department}
          tone="slate"
        />
        <InfoCard
          icon={Map}
          title={t.live.talukaScope}
          value={session?.taluka_scope ? talukaName(session.taluka_scope) : t.live.allTalukas}
          tone="slate"
        />
        <InfoCard icon={Database} title={t.settings.apiMode} value={t.settings.live} tone="emerald" />
        <InfoCard icon={Server} title="API base" value={API_BASE} tone="slate" />
        <InfoCard
          icon={KeyRound}
          title="Auth"
          value="Officer bearer token (session)"
          tone="slate"
        />
        <InfoCard
          icon={ShieldCheck}
          title="Policy locks"
          value="Sensitive / identity-hidden → human review enforced server-side"
          tone="violet"
        />
      </div>
    </div>
  )
}

const TONES: Record<string, string> = {
  amber: 'text-amber-700 bg-amber-100 dark:text-amber-300 dark:bg-amber-500/15',
  emerald: 'text-green-700 bg-green-100 dark:text-green-300 dark:bg-green-500/15',
  slate: 'text-zinc-600 bg-zinc-100 dark:text-zinc-300 dark:bg-zinc-500/15',
  violet: 'text-brand-600 bg-brand-100 dark:text-brand-300 dark:bg-brand-500/15',
}

function InfoCard({
  icon: Icon,
  title,
  value,
  tone,
}: {
  icon: typeof Database
  title: string
  value: string
  tone: string
}) {
  return (
    <div className="card flex items-center gap-3 p-4">
      <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${TONES[tone]}`}>
        <Icon className="h-4 w-4" />
      </span>
      <div className="min-w-0">
        <div className="text-[11px] font-medium uppercase tracking-wide text-zinc-400">{title}</div>
        <div className="truncate text-sm font-medium text-zinc-700 dark:text-zinc-300">{value}</div>
      </div>
    </div>
  )
}
