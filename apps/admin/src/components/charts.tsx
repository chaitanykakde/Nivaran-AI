import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { StatsResponse, GrievanceStatus } from '../lib/types'
import { useI18n } from '../i18n'
import { formatDate } from '../lib/format'

// Brand-neutral, accessible categorical palette (works light + dark).
const SERIES = {
  submitted: '#355ff2',
  resolved: '#10b981',
}
const BAR = '#355ff2'
const STATUS_COLORS: Record<GrievanceStatus, string> = {
  SUBMITTED: '#94a3b8',
  IN_REVIEW: '#f59e0b',
  RESOLVED: '#10b981',
  DISPUTED: '#ef4444',
  CLOSED: '#a1a1aa',
}

function ChartCard({
  title,
  subtitle,
  children,
  className,
}: {
  title: string
  subtitle?: string
  children: React.ReactNode
  className?: string
}) {
  return (
    <div className={`card p-5 ${className ?? ''}`}>
      <div className="mb-4">
        <h3 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">{title}</h3>
        {subtitle && <p className="text-xs text-zinc-500">{subtitle}</p>}
      </div>
      {children}
    </div>
  )
}

const tooltipStyle = {
  borderRadius: 10,
  border: '1px solid rgba(113,113,122,0.3)',
  background: 'rgba(24,24,27,0.92)',
  color: '#fafafa',
  fontSize: 12,
  padding: '8px 10px',
}

export function TrendChart({ trend }: { trend: StatsResponse['trend'] }) {
  const { t } = useI18n()
  const data = trend.map((d) => ({ ...d, label: formatDate(d.date).slice(0, 6) }))
  return (
    <ChartCard title={t.charts.trendTitle} subtitle={t.charts.trendSubtitle} className="col-span-full xl:col-span-2">
      <ResponsiveContainer width="100%" height={260}>
        <AreaChart data={data} margin={{ left: -18, right: 8, top: 4 }}>
          <defs>
            <linearGradient id="gSub" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor={SERIES.submitted} stopOpacity={0.35} />
              <stop offset="95%" stopColor={SERIES.submitted} stopOpacity={0} />
            </linearGradient>
            <linearGradient id="gRes" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor={SERIES.resolved} stopOpacity={0.35} />
              <stop offset="95%" stopColor={SERIES.resolved} stopOpacity={0} />
            </linearGradient>
          </defs>
          <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#a1a1aa' }} tickLine={false} axisLine={false} interval="preserveStartEnd" />
          <YAxis tick={{ fontSize: 11, fill: '#a1a1aa' }} tickLine={false} axisLine={false} allowDecimals={false} width={32} />
          <Tooltip contentStyle={tooltipStyle} labelStyle={{ color: '#d4d4d8' }} />
          <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
          <Area
            type="monotone"
            dataKey="submitted"
            name={t.charts.submitted}
            stroke={SERIES.submitted}
            strokeWidth={2}
            fill="url(#gSub)"
          />
          <Area
            type="monotone"
            dataKey="resolved"
            name={t.charts.resolvedSeries}
            stroke={SERIES.resolved}
            strokeWidth={2}
            fill="url(#gRes)"
          />
        </AreaChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

export function StatusDonut({ byStatus }: { byStatus: StatsResponse['by_status'] }) {
  const { t, statusLabel } = useI18n()
  const data = (Object.keys(byStatus) as GrievanceStatus[])
    .map((s) => ({ name: statusLabel(s), value: byStatus[s], key: s }))
    .filter((d) => d.value > 0)
  return (
    <ChartCard title={t.charts.statusMix}>
      <ResponsiveContainer width="100%" height={260}>
        <PieChart>
          <Pie data={data} dataKey="value" nameKey="name" innerRadius={55} outerRadius={85} paddingAngle={2} strokeWidth={0}>
            {data.map((d) => (
              <Cell key={d.key} fill={STATUS_COLORS[d.key]} />
            ))}
          </Pie>
          <Tooltip contentStyle={tooltipStyle} />
          <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
        </PieChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

export function CategoryBreakdown({ data }: { data: StatsResponse['by_category'] }) {
  const { t } = useI18n()
  const rows = data.map((d) => ({ name: d.label.replace(/ — .*/, ''), full: d.label, count: d.count }))
  return (
    <ChartCard title={t.charts.categoryBreakdown}>
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 16 }}>
          <XAxis type="number" hide allowDecimals={false} />
          <YAxis
            type="category"
            dataKey="name"
            width={110}
            tick={{ fontSize: 11, fill: '#a1a1aa' }}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip contentStyle={tooltipStyle} cursor={{ fill: 'rgba(113,113,122,0.08)' }} />
          <Bar dataKey="count" fill={BAR} radius={[0, 6, 6, 0]} barSize={16} />
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}

export function DepartmentBreakdown({ data }: { data: StatsResponse['by_department'] }) {
  const { t } = useI18n()
  const rows = data.map((d) => ({ name: d.label.replace(/\s*\(.*\)/, ''), count: d.count }))
  return (
    <ChartCard title={t.charts.departmentBreakdown}>
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={rows} margin={{ left: -18, right: 8, top: 4 }}>
          <XAxis
            dataKey="name"
            tick={{ fontSize: 10, fill: '#a1a1aa' }}
            tickLine={false}
            axisLine={false}
            interval={0}
            angle={-25}
            textAnchor="end"
            height={64}
          />
          <YAxis tick={{ fontSize: 11, fill: '#a1a1aa' }} tickLine={false} axisLine={false} allowDecimals={false} width={32} />
          <Tooltip contentStyle={tooltipStyle} cursor={{ fill: 'rgba(113,113,122,0.08)' }} />
          <Bar dataKey="count" fill="#7c3aed" radius={[6, 6, 0, 0]} barSize={22} />
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  )
}
