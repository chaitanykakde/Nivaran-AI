import { KeyRound, ShieldCheck, Database, Server } from 'lucide-react'
import { useI18n } from '../i18n'
import { PageHeader } from '../components/common'
import { IS_DEMO } from '../lib/adminApi'

export default function Settings() {
  const { t } = useI18n()
  return (
    <div className="space-y-5">
      <PageHeader title={t.settings.title} subtitle={t.settings.subtitle} />

      <div className="card p-5">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-violet-100 text-violet-600 dark:bg-violet-500/15 dark:text-violet-300">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
              {t.badges.officer} · RBAC
            </h3>
            <p className="mt-1 max-w-2xl text-sm text-zinc-600 dark:text-zinc-400">{t.settings.phaseNote}</p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <InfoCard
          icon={Database}
          title={t.settings.apiMode}
          value={IS_DEMO ? t.settings.demo : t.settings.live}
          tone={IS_DEMO ? 'amber' : 'emerald'}
        />
        <InfoCard
          icon={Server}
          title="API base"
          value="VITE_API_BASE (env-driven · server proxy)"
          tone="slate"
        />
        <InfoCard
          icon={KeyRound}
          title="Officer token"
          value="Server-side only · never in the browser"
          tone="slate"
        />
        <InfoCard
          icon={ShieldCheck}
          title="Policy locks"
          value="Sensitive categories → human review enforced"
          tone="violet"
        />
      </div>
    </div>
  )
}

const TONES: Record<string, string> = {
  amber: 'text-amber-600 bg-amber-100 dark:text-amber-300 dark:bg-amber-500/15',
  emerald: 'text-emerald-600 bg-emerald-100 dark:text-emerald-300 dark:bg-emerald-500/15',
  slate: 'text-slate-600 bg-slate-100 dark:text-slate-300 dark:bg-slate-500/15',
  violet: 'text-violet-600 bg-violet-100 dark:text-violet-300 dark:bg-violet-500/15',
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
      <span className={`flex h-9 w-9 items-center justify-center rounded-lg ${TONES[tone]}`}>
        <Icon className="h-4 w-4" />
      </span>
      <div className="min-w-0">
        <div className="text-[11px] font-medium uppercase tracking-wide text-zinc-400">{title}</div>
        <div className="truncate text-sm font-medium text-zinc-700 dark:text-zinc-300">{value}</div>
      </div>
    </div>
  )
}
