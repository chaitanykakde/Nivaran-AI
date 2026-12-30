import { useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, MotionConfig, motion, useReducedMotion } from 'framer-motion'
import { ArrowUpRight, X } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useAuth } from '../lib/auth'
import { API_BASE } from '../lib/config'
import { NumberTicker, ProviderLogo, providers, stageLabels } from '../components/telemetry/Primitives'
import './system-telemetry.css'

type Metric = number | string | null
type Stat = { stage: string; provider: string; model_id: string; total_calls: number; p50_latency_ms: Metric; p95_latency_ms: Metric;
  total_cost_inr: Metric; total_cost_usd: Metric; total_prompt_tokens: Metric; total_completion_tokens: Metric; unpriced_events: number }
type Bucket = { bucket: string; provider_calls: number | null; tokens: Metric; cost_inr: Metric }
type Summary = { avg_cost_inr_per_grievance: Metric; grievances_with_priced_usage: number; total_spend_inr: Metric; total_spend_usd: Metric;
  p50_e2e_latency_ms: Metric; zero_llm_shield_rate_pct: Metric; estimated_savings_inr: Metric; queue_depth: number; dlq_depth: number;
  retries_429_recovered: number; degraded_fallbacks: number; unpriced_events: number; provider_calls: number; known_tokens: Metric;
  pricing: { usd_inr: Metric; fx_basis: string; fx_date?: string; fx_source?: string };
  agents_breakdown: Stat[]; timeseries: Bucket[]; timeseries_bucket: 'minute' | 'hour' | 'day' }
type Run = { id: string; policy_version: string | null; lane: string | null; total_tokens: Metric; total_cost_inr: Metric;
  total_latency_ms: Metric; unpriced_events: number; status: string; created_at: string }
type Event = { id: number; stage: string; provider: string; model_id: string; prompt_tokens: Metric; cached_tokens: Metric;
  completion_tokens: Metric; latency_ms: Metric; audio_seconds: Metric; cost_inr: Metric; cost_usd: Metric; pricing_basis: string;
  pricing_source: string | null; status: string; langfuse_trace_url: string | null }

const whole = new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 })
const one = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 })
const fmt = (value: Metric, formatter = whole) => value == null ? '—' : formatter.format(Number(value))
/** Small amounts keep four decimals so real costs never read as zero. */
const cash = (code: 'INR' | 'USD') => (value: Metric) => value == null ? '—' : new Intl.NumberFormat(undefined, {
  style: 'currency', currency: code, minimumFractionDigits: 2, maximumFractionDigits: Math.abs(Number(value)) < 1 ? 4 : 2,
}).format(Number(value))
const inr = cash('INR'), usd = cash('USD')
const ms = (value: Metric) => {
  if (value == null) return '—'
  const n = Number(value)
  return n < 1000 ? `${fmt(n)} ms` : n < 60_000 ? `${fmt(n / 1000, one)} s` : n < 3_600_000 ? `${fmt(n / 60_000, one)} min` : `${fmt(n / 3_600_000, one)} h`
}
const sum = (values: Metric[]) => values.some(value => value != null) ? values.reduce<number>((total, value) => total + Number(value ?? 0), 0) : null
const plural = (n: number, word: string) => `${fmt(n)} ${word}${n === 1 ? '' : 's'}`
const dateLabel = (value: number | string) => new Date(value).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })
const timeLabel = (value: number | string) => new Date(value).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })
const modelName = (id: string) => id.replace(/^(deepseek-ai|models)\//, '')
const outcomes: Record<string, string> = { SUCCESS: 'Succeeded', ERROR: 'Failed', TIMEOUT: 'Timed out', RATE_LIMITED_429: 'Rate limited', FALLBACK: 'Used fallback', SHORT_CIRCUIT: 'Stopped by rule' }
const pricingBasis: Record<string, string> = { LIST_RATE_ESTIMATE: 'Published rate', RECORDED_ESTIMATE: 'Published rate', NO_PROVIDER_CHARGE: 'No charge', UNAVAILABLE: 'Not priced' }
const windows = { '1h': '1 hour', '24h': '24 hours', '7d': '7 days', all: 'All time' }
const metrics = { cost_inr: 'Spend', provider_calls: 'Calls', tokens: 'Tokens' }
const stepMs = { minute: 60_000, hour: 3_600_000, day: 86_400_000 }
const traceUrl = (url: string | null) => url && /^https:\/\/(?:us\.|eu\.)?cloud\.langfuse\.com\/project\/[a-zA-Z0-9]+\/traces\/[a-f0-9]{32}$/.test(url) ? url : null
const runName = (id: string) => /^(GRV|INC)-/.test(id) ? id : id.startsWith('event-') ? `Single call ${id.slice(6)}` : `Intake session ${id.slice(0, 8)}`

function useRead<T>(path: string, token: string, refresh: number) {
  const [state, setState] = useState<{ path: string; token: string; data?: T; error?: string; fetchedAt?: number }>()
  useEffect(() => {
    if (!path || !token) return
    const abort = new AbortController()
    fetch(API_BASE + '/api/superadmin/telemetry/' + path, {
      headers: { Authorization: `Bearer ${token}` }, signal: abort.signal, cache: 'no-store',
    }).then(async response => {
      if (!response.ok) throw Error(response.status === 403 ? 'Super Admin access required.' : 'Telemetry is unavailable. Refresh to retry.')
      const data = await response.json() as T
      if (!abort.signal.aborted) setState({ path, token, data, fetchedAt: Date.now() })
    }).catch((error: Error) => {
      if (!abort.signal.aborted) setState(previous => ({ ...(previous?.path === path && previous.token === token ? previous : {}), path, token, error: error.message }))
    })
    return () => abort.abort()
  }, [path, token, refresh])
  return state?.path === path && state.token === token ? state : undefined
}

/** Quiet periods between records are zero; time before the first record stays empty. */
function timeline(rows: Bucket[], step: number) {
  if (!rows.length) return []
  const known = new Map(rows.map(row => [new Date(row.bucket).getTime(), row]))
  const first = Math.min(...known.keys()), last = Math.max(...known.keys())
  const points = []
  for (let time = Math.min(first, last - 11 * step); time <= last; time += step) {
    const row = known.get(time), quiet = time < first ? null : 0
    points.push({ time, cost_inr: row ? Number(row.cost_inr ?? 0) : quiet, provider_calls: row ? row.provider_calls : quiet, tokens: row ? Number(row.tokens ?? 0) : quiet })
  }
  return points
}

function Segmented<T extends string>({ label, options, value, onChange }: { label: string; options: Record<T, string>; value: T; onChange: (value: T) => void }) {
  return <div className="st-segmented" role="group" aria-label={label}>{(Object.keys(options) as T[]).map(key =>
    <button type="button" key={key} aria-pressed={key === value} onClick={() => onChange(key)}>{options[key]}</button>)}</div>
}

export default function SystemTelemetry() {
  const reduced = useReducedMotion()
  const { session } = useAuth()
  const [window, setWindow] = useState<keyof typeof windows>('all')
  const [metric, setMetric] = useState<keyof typeof metrics>('cost_inr')
  const [live, setLive] = useState(true)
  const [refresh, bump] = useState(0)
  const [stage, setStage] = useState('')
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [selected, select] = useState('')
  const runsRef = useRef<HTMLElement>(null)
  useEffect(() => {
    if (!live) return
    const timer = globalThis.setInterval(() => { if (!document.hidden) bump(x => x + 1) }, 15000)
    return () => globalThis.clearInterval(timer)
  }, [live])
  useEffect(() => {
    if (!selected) return
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape') select('') }
    globalThis.addEventListener('keydown', close)
    return () => globalThis.removeEventListener('keydown', close)
  }, [selected])
  const token = session?.token ?? ''
  const summary = useRead<Summary>('summary?window=' + window, token, refresh)
  const query = new URLSearchParams({ limit: '25', search, ...(stage ? { stage } : {}), ...(status ? { status } : {}) })
  const runs = useRead<{ runs: Run[] }>('runs?' + query, token, refresh)
  const detail = useRead<{ events: Event[] }>(selected ? 'runs/' + encodeURIComponent(selected) : '', token, refresh)
  const data = summary?.data
  const points = useMemo(() => data ? timeline(data.timeseries, stepMs[data.timeseries_bucket]) : [], [data])
  const axisLabel = data?.timeseries_bucket === 'day' ? (value: number) => new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) : timeLabel
  const metricFormat = metric === 'cost_inr' ? inr : fmt
  const byProvider = data ? Object.entries(providers).map(([id, brand]) => {
    const rows = data.agents_breakdown.filter(row => row.provider === id)
    const input = sum(rows.map(row => row.total_prompt_tokens)), output = sum(rows.map(row => row.total_completion_tokens))
    return { id, name: brand.name, calls: rows.reduce((n, row) => n + row.total_calls, 0), cost: sum(rows.map(row => row.total_cost_inr)),
      detail: id === 'deepgram' ? 'Billed by audio length and characters' : input == null && output == null ? 'No tokens reported'
        : `${fmt(input ?? 0)} tokens in, ${fmt(output ?? 0)} out` }
  }) : []
  const stages = data ? Object.keys(stageLabels).flatMap(key => {
    const rows = data.agents_breakdown.filter(row => row.stage === key)
    return rows.length ? rows.map(row => ({ key, row: row as Stat | null })) : [{ key, row: null as Stat | null }]
  }) : []
  const showStage = (key: string) => {
    setStage(key)
    runsRef.current?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' })
  }

  return <MotionConfig reducedMotion="user"><div className="st-page"><div className="st-inner">
    <header className="st-header">
      <div><h1>System telemetry</h1>
        <p className="st-meta" role="status">{summary?.fetchedAt ? `Updated ${timeLabel(summary.fetchedAt)}` : 'Loading'}
          <button type="button" className="st-text-button" onClick={() => setLive(current => !current)}>{live ? 'Pause updates' : 'Resume updates'}</button></p></div>
      <div className="st-actions"><Segmented label="Time range" options={windows} value={window} onChange={setWindow}/>
        <button type="button" className="st-primary" onClick={() => bump(current => current + 1)}>Refresh</button></div>
    </header>
    {summary?.error && <p role="alert" className="st-alert">{summary.error}</p>}
    {!data && !summary?.error && <div className="st-skeleton st-skeleton-tall" aria-hidden/>}
    {data && <>
      <section aria-label="Spend">
        <div className="st-summary">
          <div><h2 className="st-label">Estimated AI spend</h2>
            <p className="st-hero"><NumberTicker value={data.total_spend_inr == null ? null : Number(data.total_spend_inr)} format={inr}/></p>
            <p className="st-meta">{usd(data.total_spend_usd)}{data.unpriced_events > 0 && <span className="st-badge">{plural(data.unpriced_events, 'call')} not priced</span>}</p></div>
          <dl className="st-facts">
            <div><dt>AI calls</dt><dd>{fmt(data.provider_calls)}</dd></div>
            <div><dt>Tokens</dt><dd>{fmt(data.known_tokens)}</dd></div>
            <div><dt>Average per grievance</dt><dd>{inr(data.avg_cost_inr_per_grievance)}</dd></div>
          </dl>
        </div>
        <div className="st-chart-head"><h3>{metrics[metric]} per {data.timeseries_bucket}</h3><Segmented label="Chart metric" options={metrics} value={metric} onChange={setMetric}/></div>
        {points.length ? <div className="st-chart"><ResponsiveContainer width="100%" height={240}><BarChart data={points} margin={{ top: 8, right: 0, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--st-line)"/>
          <XAxis dataKey="time" tickFormatter={axisLabel} minTickGap={32} tickLine={false} axisLine={false} tick={{ fontSize: 12, fill: 'var(--st-muted)' }}/>
          <YAxis width={64} tickCount={4} tickFormatter={value => metricFormat(value)} axisLine={false} tickLine={false} allowDecimals={metric === 'cost_inr'} tick={{ fontSize: 12, fill: 'var(--st-muted)' }}/>
          <Tooltip cursor={{ fill: 'var(--st-surface)' }} labelFormatter={value => dateLabel(Number(value))} formatter={value => [metricFormat(Number(value)), metrics[metric]]}
            contentStyle={{ background: 'var(--st-bg)', border: '1px solid var(--st-line)', borderRadius: 8, fontSize: 13 }}/>
          <Bar dataKey={metric} fill="var(--st-bar)" radius={[4, 4, 0, 0]} maxBarSize={40} isAnimationActive={!reduced} animationDuration={400}/>
        </BarChart></ResponsiveContainer></div> : <p className="st-empty">No activity in this time range.</p>}
      </section>

      <section><h2>Providers</h2>
        <div className="st-providers">{byProvider.map(item => <article key={item.id} className="st-provider">
          <h3><ProviderLogo provider={item.id}/>{item.name}</h3>
          <p className="st-provider-cost">{item.calls === 0 ? inr(0) : item.cost == null ? 'Not priced' : inr(item.cost)}</p>
          <p className="st-meta">{item.calls === 0 ? 'No calls' : item.detail}</p>
        </article>)}</div>
      </section>

      <section><h2>Stages</h2>
        <div className="st-table"><table><thead><tr><th>Stage</th><th>Calls</th><th>Tokens in</th><th>Tokens out</th><th>Typical time</th><th>Slowest 5%</th><th>Cost</th></tr></thead>
          <tbody>{stages.map(({ key, row }) => {
            const ai = row && row.provider !== 'deterministic'
            return <tr key={key + (row?.model_id ?? '')} data-idle={!row} onClick={row ? () => showStage(key) : undefined}>
              <td><div className="st-stage"><ProviderLogo provider={row?.provider}/><div>
                {row ? <button type="button" aria-label={`Show ${stageLabels[key]} runs`}>{stageLabels[key]}</button> : <span>{stageLabels[key]}</span>}
                <small>{!row ? 'No calls' : ai ? modelName(row.model_id) : 'Built-in rule'}</small></div></div></td>
              <td>{row ? fmt(row.total_calls) : '—'}</td><td>{ai ? fmt(row.total_prompt_tokens) : '—'}</td><td>{ai ? fmt(row.total_completion_tokens) : '—'}</td>
              <td>{ms(row?.p50_latency_ms ?? null)}</td><td>{ms(row?.p95_latency_ms ?? null)}</td>
              <td className="st-strong">{!row ? '—' : !ai ? 'Free' : row.total_cost_inr == null ? <span className="st-badge">Not priced</span> : inr(row.total_cost_inr)}</td></tr>
          })}</tbody></table></div>
      </section>

      <section><h2>Operations</h2>
        <dl className="st-facts st-operations">
          <div><dt>Jobs waiting</dt><dd>{fmt(data.queue_depth)}</dd></div>
          <div><dt>Failed jobs</dt><dd>{data.dlq_depth > 0 ? <span className="st-badge st-badge-lg">{fmt(data.dlq_depth)} failed</span> : '0'}</dd></div>
          <div><dt>Rate limits recovered</dt><dd>{fmt(data.retries_429_recovered)}</dd></div>
          <div><dt>Fallbacks used</dt><dd>{fmt(data.degraded_fallbacks)}</dd></div>
          <div><dt>Stopped before AI</dt><dd>{data.zero_llm_shield_rate_pct == null ? '—' : `${fmt(data.zero_llm_shield_rate_pct)}%`}</dd></div>
          <div><dt>Estimated cost avoided</dt><dd>{inr(data.estimated_savings_inr)}</dd></div>
          <div><dt>Typical resolution time</dt><dd>{ms(data.p50_e2e_latency_ms)}</dd></div>
        </dl>
      </section>
    </>}

    <section ref={runsRef} className="st-runs"><h2>Recent runs</h2>
      <div className="st-filters">
        <input aria-label="Search by grievance or incident ID" value={search} onChange={event => setSearch(event.target.value)} placeholder="Search GRV or INC" maxLength={64}/>
        <select aria-label="Stage" value={stage} onChange={event => setStage(event.target.value)}><option value="">All stages</option>{Object.entries(stageLabels).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select>
        <select aria-label="Outcome" value={status} onChange={event => setStatus(event.target.value)}><option value="">All outcomes</option>{Object.entries(outcomes).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select>
        {(search || stage || status) && <button type="button" className="st-text-button" onClick={() => { setSearch(''); setStage(''); setStatus('') }}>Clear filters</button>}
      </div>
      {runs?.error && <p role="alert" className="st-alert">{runs.error}</p>}
      {!runs && <div className="st-skeleton" aria-hidden/>}
      {runs?.data && (runs.data.runs.length ? <div className="st-table"><table><thead><tr><th>Run</th><th>Last activity</th><th>Tokens</th><th>Time</th><th>Cost</th></tr></thead>
        <tbody>{runs.data.runs.map(row => <tr key={row.id} onClick={() => select(row.id)}>
          <td><button type="button" title={row.id}>{runName(row.id)}</button>{row.status !== 'SUCCESS' && <span className="st-badge">{outcomes[row.status] ?? row.status}</span>}</td>
          <td>{dateLabel(row.created_at)}</td><td>{fmt(row.total_tokens)}</td><td>{ms(row.total_latency_ms)}</td>
          <td className="st-strong">{inr(row.total_cost_inr)}{row.unpriced_events > 0 && <small>{fmt(row.unpriced_events)} not priced</small>}</td></tr>)}</tbody></table></div>
        : <p className="st-empty">No runs match these filters.</p>)}
    </section>

    {data?.pricing && <details className="st-pricing"><summary>How costs are estimated</summary>
      <p>Tokens, audio minutes and spoken characters are multiplied by each provider's published rate. Calls that report no usage are left out of the total. These are estimates, not invoices.</p>
      <p>Converted at ₹{fmt(data.pricing.usd_inr, new Intl.NumberFormat(undefined, { maximumFractionDigits: 4 }))} per US dollar. {data.pricing.fx_basis}{data.pricing.fx_date && `, ${data.pricing.fx_date}`}.</p>
      <p className="st-sources">{[['DeepSeek rates', 'https://deploy.com/pricing'], ['Gemini rates', 'https://developers.googleblog.com/gemini-embedding-available-gemini-api/'],
        ['Deepgram rates', 'https://deepgram.com/pricing'], ['Exchange rate', data.pricing.fx_source]].map(([label, url]) => url && <a key={label} href={url} target="_blank" rel="noreferrer">{label}<ArrowUpRight size={14} aria-hidden/></a>)}</p>
    </details>}
  </div>

    <AnimatePresence>{selected && <motion.div className="st-overlay" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: .15 }} onClick={() => select('')}>
      <motion.aside role="dialog" aria-modal="true" aria-label="Run details" className="st-drawer" initial={{ x: '100%' }} animate={{ x: 0 }} exit={{ x: '100%' }} transition={{ type: 'spring', bounce: 0, duration: .3 }} onClick={event => event.stopPropagation()}>
        <header><div><h2>{runName(selected)}</h2>{detail?.data && <p className="st-meta">{plural(detail.data.events.length, 'step')}, {inr(sum(detail.data.events.map(event => event.cost_inr)))}</p>}</div>
          <button type="button" autoFocus className="st-icon-button" onClick={() => select('')} aria-label="Close"><X size={20}/></button></header>
        {detail?.error && <p role="alert" className="st-alert">{detail.error}</p>}
        {!detail && <div className="st-skeleton" aria-hidden/>}
        <ol className="st-events">{detail?.data?.events.map(event => {
          const url = traceUrl(event.langfuse_trace_url), ai = event.provider !== 'deterministic'
          return <li key={event.id}><ProviderLogo provider={event.provider}/><div>
            <p className="st-event-title"><span>{stageLabels[event.stage] ?? event.stage}{event.status !== 'SUCCESS' && <span className="st-badge">{outcomes[event.status] ?? event.status}</span>}</span><span>{ai ? inr(event.cost_inr) : 'Free'}</span></p>
            <p className="st-meta">{ai ? modelName(event.model_id) : 'Built-in rule'}, {ms(event.latency_ms)}</p>
            {ai && <p className="st-meta">{event.prompt_tokens != null && `${fmt(event.prompt_tokens)} in${event.cached_tokens != null ? ` (${fmt(event.cached_tokens)} cached)` : ''}`}{event.completion_tokens != null && `, ${fmt(event.completion_tokens)} out`}{event.audio_seconds != null && `${fmt(event.audio_seconds, one)} s audio`}</p>}
            {ai && <p className="st-sources">{event.pricing_source ? <a href={event.pricing_source} target="_blank" rel="noreferrer">{pricingBasis[event.pricing_basis] ?? 'Rate'}<ArrowUpRight size={14} aria-hidden/></a> : pricingBasis[event.pricing_basis]}
              {url && <a href={url} target="_blank" rel="noreferrer">Langfuse trace<ArrowUpRight size={14} aria-hidden/></a>}</p>}
          </div></li>
        })}</ol>
      </motion.aside>
    </motion.div>}</AnimatePresence>
  </div></MotionConfig>
}
