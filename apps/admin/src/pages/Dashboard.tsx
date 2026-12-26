import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import {
  FileWarning,
  Layers,
  CalendarClock,
  Activity,
  TrendingUp,
  AlertOctagon,
  RefreshCw,
  Lock,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { useReference } from '../lib/reference'
import { useAuthedQuery } from '../lib/useApi'
import { getAnalytics } from '../lib/api'
import { useI18n } from '../i18n'
import { PageHeader, Spinner, ErrorState, EmptyState, StatTile } from '../components/common'
import { prettify, StatusBadge } from '../components/badges'

// Volume = brand accent; problem signals = red. One consistent mapping.
const BRAND = '#4f46e5'
const DANGER = '#e11d48'
const GRID = 'rgba(113,113,122,0.14)'
const tooltipStyle = {
  borderRadius: 10,
  border: '1px solid rgba(113,113,122,0.28)',
  background: 'rgba(24,24,27,0.94)',
  color: '#fafafa',
  fontSize: 12,
  padding: '8px 11px',
}

// Traffic-light KPI accents: a "problem" metric is red when >0, green when 0.
const ACCENT = {
  brand: 'text-brand-600 bg-brand-100 dark:text-brand-300 dark:bg-brand-500/15',
  neutral: 'text-zinc-600 bg-zinc-100 dark:text-zinc-300 dark:bg-zinc-500/15',
  red: 'text-red-600 bg-red-100 dark:text-red-300 dark:bg-red-500/15',
  green: 'text-emerald-600 bg-emerald-100 dark:text-emerald-300 dark:bg-emerald-500/15',
}
const problemAccent = (n: number) => (n > 0 ? ACCENT.red : ACCENT.green)
const problemHint = (n: number, bad: string) => (n > 0 ? bad : 'All clear')

function SectionTitle({ children, hint }: { children: React.ReactNode; hint?: string }) {
  return (
    <div className="mb-3">
      <h2 className="text-[11px] font-semibold uppercase tracking-eyebrow text-zinc-400">{children}</h2>
      {hint && <p className="mt-0.5 text-xs text-zinc-500">{hint}</p>}
    </div>
  )
}

function ChartCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="card p-5">
      <h3 className="mb-5 text-sm font-semibold text-zinc-900 dark:text-zinc-100">{title}</h3>
      {children}
    </div>
  )
}

function HBar({
  data,
  color = BRAND,
}: {
  data: { label: string; value: number }[]
  color?: string
}) {
  const { t } = useI18n()
  if (data.length === 0) return <EmptyState title={t.analytics.noData} />
  const height = Math.max(180, data.length * 40)
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ left: 8, right: 36 }}>
        <CartesianGrid horizontal={false} stroke={GRID} strokeDasharray="3 3" />
        <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: '#a1a1aa' }} tickLine={false} axisLine={false} />
        <YAxis
          type="category"
          dataKey="label"
          width={132}
          tick={{ fontSize: 11, fill: '#a1a1aa' }}
          tickLine={false}
          axisLine={false}
        />
        <Tooltip contentStyle={tooltipStyle} cursor={{ fill: 'rgba(113,113,122,0.08)' }} />
        <Bar dataKey="value" fill={color} radius={[0, 6, 6, 0]} barSize={18}>
          <LabelList
            dataKey="value"
            position="right"
            className="tabular-nums"
            style={{ fontSize: 11, fontWeight: 600, fill: '#a1a1aa' }}
          />
          {data.map((d) => (
            <Cell key={d.label} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

export default function Dashboard() {
  const { isReadOnly } = useAuth()
  const navigate = useNavigate()
  const { deptName, talukaName } = useReference()
  const { t } = useI18n()
  const { data, loading, error, refetch } = useAuthedQuery('analytics', getAnalytics)

  if (loading && !data) {
    return (
      <div className="space-y-5">
        <PageHeader title={t.analytics.title} subtitle={t.analytics.subtitle} />
        <Spinner label={t.common.loading} />
      </div>
    )
  }
  if (error && !data) {
    return (
      <div className="space-y-5">
        <PageHeader title={t.analytics.title} subtitle={t.analytics.subtitle} />
        <ErrorState title={t.live.errorTitle} message={error} onRetry={refetch} retryLabel={t.live.retry} />
      </div>
    )
  }
  if (!data) return null

  const readOnly = data.read_only || isReadOnly
  const vol = data.volume ?? {}
  const totalDisputes = data.by_department.reduce((s, d) => s + (d.disputes || 0), 0)

  const grievances = vol.grievances ?? 0
  const incidents = vol.incidents ?? 0
  const slaBreaches = vol.sla_breaches ?? 0
  const degraded = vol.degraded_vector ?? 0
  const spikes = data.post_closure_spikes ?? 0

  const deptBars = data.by_department.map((d) => ({ label: deptName(d.department_id), value: d.n }))
  const talukaBars = data.by_taluka.map((d) => ({ label: talukaName(d.taluka_id), value: d.n }))
  const escalationBars = data.escalations.map((e) => ({ label: prettify(e.reason_code), value: e.n }))

  return (
    <div className="space-y-8">
      <PageHeader
        title={t.analytics.title}
        subtitle={t.analytics.subtitle}
        actions={
          <button onClick={refetch} className="btn-ghost" aria-label={t.live.refresh}>
            <RefreshCw className="h-4 w-4" />
            {t.live.refresh}
          </button>
        }
      />

      {readOnly && (
        <div className="flex items-center gap-2 rounded-lg border border-brand-200 bg-brand-50 px-4 py-2.5 text-sm text-brand-700 dark:border-brand-500/30 dark:bg-brand-500/10 dark:text-brand-300">
          <Lock className="h-4 w-4" />
          {t.analytics.readOnlyBanner}
        </div>
      )}

      {/* KPI row — volume on the left, traffic-light health signals on the right */}
      <section>
        <SectionTitle hint="Live totals across your scope">Overview</SectionTitle>
        <div className="grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 xl:grid-cols-6">
          <StatTile
            icon={FileWarning}
            label={t.analytics.totalGrievances}
            value={grievances}
            hint="Total in scope"
            to="/cases"
            accent={ACCENT.brand}
          />
          <StatTile icon={Layers} label={t.analytics.incidents} value={incidents} to="/incidents" hint="Clustered cases" accent={ACCENT.neutral} />
          <StatTile
            icon={CalendarClock}
            label={t.analytics.slaBreaches}
            value={slaBreaches}
            hint={problemHint(slaBreaches, 'Past deadline')}
            accent={problemAccent(slaBreaches)}
          />
          <StatTile
            icon={AlertOctagon}
            label={t.analytics.disputes}
            value={totalDisputes}
            hint={problemHint(totalDisputes, 'Citizen disputes')}
            accent={problemAccent(totalDisputes)}
          />
          <StatTile
            icon={TrendingUp}
            label={t.analytics.postClosureSpikes}
            value={spikes}
            hint={problemHint(spikes, 'Reopened after close')}
            accent={problemAccent(spikes)}
          />
          <StatTile
            icon={Activity}
            label={t.analytics.degradedVector}
            value={degraded}
            hint={problemHint(degraded, 'Retrieval degraded')}
            accent={problemAccent(degraded)}
          />
        </div>
      </section>

      {/* Workload distribution — pure volume, brand accent */}
      <section>
        <SectionTitle hint="Where cases are concentrated">Workload</SectionTitle>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <ChartCard title={t.analytics.byDepartment}>
            <HBar data={deptBars} color={BRAND} />
          </ChartCard>
          <ChartCard title={t.analytics.byTaluka}>
            <HBar data={talukaBars} color={BRAND} />
          </ChartCard>
        </div>
      </section>

      {/* Problem signals — escalations + the department scorecard, red accents */}
      <section>
        <SectionTitle hint="Escalations, breaches and disputes that need attention">Problem signals</SectionTitle>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <ChartCard title={t.analytics.escalations}>
            <HBar data={escalationBars} color={DANGER} />
          </ChartCard>

          {/* Department scorecard with SLA + disputes */}
          <div className="card overflow-hidden">
            <div className="border-b border-zinc-200 px-5 py-4 text-sm font-semibold text-zinc-900 dark:border-zinc-800 dark:text-zinc-100">
              {t.analytics.byDepartment}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-zinc-200 bg-zinc-50 text-left text-[11px] font-semibold uppercase tracking-eyebrow text-zinc-400 dark:border-zinc-800 dark:bg-zinc-900/60">
                    <th className="px-5 py-3">{t.analytics.department}</th>
                    <th className="px-5 py-3 text-right">{t.analytics.count}</th>
                    <th className="px-5 py-3 text-right">{t.analytics.slaBreaches}</th>
                    <th className="px-5 py-3 text-right">{t.analytics.disputes}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
                  {data.by_department.map((d) => (
                    <tr
                      key={d.department_id ?? 'none'}
                      onClick={() => navigate(`/cases?department_id=${d.department_id ?? ''}`)}
                      className="cursor-pointer hover:bg-zinc-50 dark:hover:bg-zinc-800/50">
                      <td className="px-5 py-3 text-zinc-700 dark:text-zinc-300">{deptName(d.department_id)}</td>
                      <td className="px-5 py-3 text-right tabular-nums text-zinc-700 dark:text-zinc-300">{d.n}</td>
                      <td className="px-5 py-3 text-right tabular-nums">
                        <NumCell n={d.sla_breaches} />
                      </td>
                      <td className="px-5 py-3 text-right tabular-nums">
                        <NumCell n={d.disputes} />
                      </td>
                    </tr>
                  ))}
                  {data.by_department.length === 0 && (
                    <tr>
                      <td colSpan={4} className="px-5 py-8 text-center text-sm text-zinc-500">
                        {t.analytics.noData}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </section>

      {/* Detailed breakdown — dept × taluka matrix + queue health */}
      <section>
        <SectionTitle hint="Full breakdown and outbox queue health">Breakdown</SectionTitle>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {/* Dept × taluka */}
          <div className="card overflow-hidden">
            <div className="border-b border-zinc-200 px-5 py-4 text-sm font-semibold text-zinc-900 dark:border-zinc-800 dark:text-zinc-100">
              {t.analytics.deptTaluka}
            </div>
            <div className="max-h-[360px] overflow-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0">
                  <tr className="border-b border-zinc-200 bg-zinc-50 text-left text-[11px] font-semibold uppercase tracking-eyebrow text-zinc-400 dark:border-zinc-800 dark:bg-zinc-900/60">
                    <th className="px-5 py-3">{t.analytics.department}</th>
                    <th className="px-5 py-3">{t.analytics.taluka}</th>
                    <th className="px-5 py-3 text-right">{t.analytics.count}</th>
                    <th className="px-5 py-3 text-right">{t.analytics.slaBreaches}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
                  {data.dept_taluka.map((d, i) => (
                    <tr
                      key={i}
                      onClick={() =>
                        navigate(`/cases?department_id=${d.department_id ?? ''}&taluka_id=${d.taluka_id ?? ''}`)
                      }
                      className="cursor-pointer hover:bg-zinc-50 dark:hover:bg-zinc-800/50">
                      <td className="px-5 py-3 text-zinc-700 dark:text-zinc-300">{deptName(d.department_id)}</td>
                      <td className="px-5 py-3 text-zinc-600 dark:text-zinc-400">{talukaName(d.taluka_id)}</td>
                      <td className="px-5 py-3 text-right tabular-nums text-zinc-700 dark:text-zinc-300">{d.n}</td>
                      <td className="px-5 py-3 text-right tabular-nums">
                        <NumCell n={d.sla_breaches} />
                      </td>
                    </tr>
                  ))}
                  {data.dept_taluka.length === 0 && (
                    <tr>
                      <td colSpan={4} className="px-5 py-8 text-center text-sm text-zinc-500">
                        {t.analytics.noData}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Queue health */}
          <ChartCard title={t.analytics.queueHealth}>
            {data.queue_health.length === 0 ? (
              <EmptyState title={t.analytics.noData} />
            ) : (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {data.queue_health.map((q) => (
                  <div
                    key={q.status}
                    className="rounded-xl border border-zinc-200 bg-zinc-50 p-4 transition-colors hover:border-zinc-300 dark:border-zinc-800 dark:bg-zinc-900/60 dark:hover:border-zinc-700"
                  >
                    <StatusBadge status={q.status} />
                    <div className="mt-2 text-2xl font-semibold tabular-nums tracking-tight text-zinc-900 dark:text-zinc-50">
                      {q.n}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </ChartCard>
        </div>
      </section>
    </div>
  )
}

/** A right-aligned count that goes red when there is a problem, muted when zero. */
function NumCell({ n }: { n: number }) {
  if (!n) return <span className="text-zinc-300 dark:text-zinc-600">0</span>
  return <span className="font-semibold text-red-600 dark:text-red-400">{n}</span>
}
