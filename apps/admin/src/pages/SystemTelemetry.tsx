import { useEffect, useState } from 'react'
import { AnimatePresence, MotionConfig, motion } from 'framer-motion'
import { Activity, ArrowUpRight, RefreshCw, X } from 'lucide-react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useAuth } from '../lib/auth'
import { API_BASE } from '../lib/config'
import { AnimatedPipelineBeam, NumberTicker, stageLabels } from '../components/telemetry/Primitives'
import './system-telemetry.css'

type Metric = number | string | null
type Stat = { stage: string; provider: string; model_id: string; total_calls: number; avg_prompt_tokens: Metric;
  avg_completion_tokens: Metric; avg_latency_ms: Metric; p50_latency_ms: number | null; p95_latency_ms: number | null;
  avg_cost_inr: Metric; total_cost_inr: number | null }
type Summary = { total_grievances_processed: number; total_incidents_processed: number; avg_cost_inr_per_grievance: Metric;
  avg_cost_usd_per_grievance: Metric; total_spend_inr: Metric; avg_e2e_latency_ms: Metric; p50_e2e_latency_ms: Metric;
  p95_e2e_latency_ms: Metric; zero_llm_shield_rate_pct: Metric; estimated_savings_inr: Metric; active_policy_version: string | null;
  queue_depth: number; dlq_depth: number; retries_429_recovered: number; degraded_fallbacks: number; unpriced_events: number;
  agents_breakdown: Stat[]; pipeline_waterfall: Stat[];
  deterministic_savings: { stage: string; runs: number; avg_latency_ms: Metric; short_circuits: number; avoided_cost_inr: Metric }[];
  timeseries: { bucket: string; requests: number; tokens: Metric; cost_inr: Metric }[] }
type Run = { id: string; policy_version: string | null; lane: string | null; total_tokens: Metric; total_cost_inr: Metric;
  total_latency_ms: Metric; status: string; langfuse_trace_url: string | null }
type Event = { id: number; stage: string; provider: string; model_id: string; prompt_tokens: Metric; cached_tokens: Metric;
  completion_tokens: Metric; latency_ms: Metric; audio_seconds: Metric; cost_inr: Metric; status: string; langfuse_trace_url: string | null }
const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 })
const currency = (code: string) => new Intl.NumberFormat(undefined, { style: 'currency', currency: code, maximumFractionDigits: 6 })
const inr = currency('INR'), usd = currency('USD')
const fmt = (value: Metric, formatter = number) => value == null ? '—' : formatter.format(Number(value))
const money = (value: Metric) => fmt(value, inr)
const ms = (value: Metric) => value == null ? '—' : `${fmt(value)} ms`
const trace = (url: string | null) => url && /^https:\/\/(?:us\.|eu\.)?cloud\.langfuse\.com\/project\/[a-zA-Z0-9]+\/traces\/[a-f0-9]{32}$/.test(url)
  ? <a href={url} target="_blank" rel="noreferrer">Langfuse <ArrowUpRight size={13}/></a> : null

function useRead<T>(path: string, token: string, refresh: number) {
  const [state, setState] = useState<{ path: string; data?: T; error?: string }>()
  useEffect(() => {
    if (!path || !token) return
    const abort = new AbortController()
    fetch(API_BASE + '/api/superadmin/telemetry/' + path, {
      headers: { Authorization: `Bearer ${token}` }, signal: abort.signal, cache: 'no-store',
    }).then(async response => {
      if (!response.ok) throw Error(response.status === 403 ? 'Super Admin access required.' : 'Telemetry is unavailable. Refresh to retry.')
      const data = await response.json() as T
      if (!abort.signal.aborted) setState({ path, data })
    }).catch((error: Error) => {
      if (!abort.signal.aborted) setState(previous => ({ path, data: previous?.path === path ? previous.data : undefined, error: error.message }))
    })
    return () => abort.abort()
  }, [path, token, refresh])
  return state?.path === path ? state : undefined
}

export default function SystemTelemetry() {
  const { session } = useAuth()
  const [window, setWindow] = useState('24h')
  const [live, setLive] = useState(true)
  const [refresh, bump] = useState(0)
  const [stage, setStage] = useState('')
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [selected, select] = useState('')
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
  const query = new URLSearchParams({ limit:'25', search, ...(stage ? {stage} : {}), ...(status ? {status} : {}) })
  const runs = useRead<{runs: Run[]}>('runs?' + query, token, refresh)
  const detail = useRead<{events: Event[]}>(selected ? 'runs/' + encodeURIComponent(selected) : '', token, refresh)
  const data = summary?.data
  const series = data?.timeseries.map(x => ({...x, time: new Date(x.bucket).toLocaleString(undefined, {month:'short',day:'numeric',hour:'numeric'}), cost: x.cost_inr == null ? null : Number(x.cost_inr), tokens: x.tokens == null ? null : Number(x.tokens)})) ?? []
  const waterfall = data?.pipeline_waterfall.map(x => ({...x, name: stageLabels[x.stage] ?? x.stage})) ?? []
  const kpis: {label:string; value: Metric; format?: Intl.NumberFormat; note:string}[] = data ? [
    {label:'Average cost per grievance',value:data.avg_cost_inr_per_grievance,format:inr,note:`${fmt(data.avg_cost_usd_per_grievance,usd)} · ${data.total_grievances_processed} grievances`},
    {label:'Policy Shield short-circuits',value:data.zero_llm_shield_rate_pct,note:`${money(data.estimated_savings_inr)} estimated avoided cost`},
    {label:'Average resolution time',value:data.avg_e2e_latency_ms,note:`p50 ${ms(data.p50_e2e_latency_ms)} · p95 ${ms(data.p95_e2e_latency_ms)}`},
    {label:'Pending outbox jobs',value:data.queue_depth,note:`${data.dlq_depth} failed · ${data.retries_429_recovered} recovered 429s · ${data.degraded_fallbacks} fallbacks`},
  ] : []
  return <MotionConfig reducedMotion="user"><main className="usage-page">
    <header className="usage-header"><div><h1>System Telemetry &amp; Cost</h1><p>Provider usage, routing safeguards and outbox load.</p></div>
      <div className="usage-controls"><span className="usage-live"><Activity size={16}/> {live ? 'Live telemetry' : 'Paused'}{data?.active_policy_version ? ` · ${data.active_policy_version}` : ''}</span>
        <label><input type="checkbox" checked={live} onChange={e => setLive(e.target.checked)}/> Auto-refresh</label>
        <button onClick={() => bump(x => x+1)} aria-label="Refresh telemetry"><RefreshCw size={16}/></button></div>
    </header>
    <div className="usage-tabs" aria-label="Time window">{['1h','24h','7d','all'].map(item =>
      <button key={item} onClick={() => setWindow(item)} aria-pressed={item === window}>
        {item === window && <motion.span className="usage-tab-pill" layoutId="usage-window"/>}<span>{item === 'all' ? 'All' : item}</span>
      </button>)}</div>
    {summary?.error && <p role="alert">{summary.error}</p>}
    {!summary && <div role="status" aria-label="Loading summary" className="usage-skeleton"/>}
    {data && <>
      <section className="usage-kpis" aria-label="Executive KPIs">{kpis.map((item, i) => <motion.article className="usage-card" key={item.label} initial={{opacity:0,y:8}} animate={{opacity:1,y:0}} transition={{delay:i*.035}}>
        <h2>{item.label}</h2><strong><NumberTicker value={item.value == null ? null : Number(item.value)} format={n => item.label.startsWith('Policy') ? `${fmt(n)}%` : item.label.includes('time') ? ms(n) : fmt(n,item.format)}/></strong><p>{item.note}</p>
        {series.length>1 && <ResponsiveContainer height={28}><AreaChart data={series}><Area dataKey={i === 0 ? 'cost' : 'requests'} stroke={i === 1 ? '#047857' : '#4f46e5'} fill="none" isAnimationActive={false}/></AreaChart></ResponsiveContainer>}
      </motion.article>)}</section>
      <section className="usage-card"><h2>Pipeline flow</h2><AnimatedPipelineBeam stats={waterfall} selected={stage} onSelect={value => setStage(stage===value?'':value)} money={money}/>
        {waterfall.length > 0 ? <ResponsiveContainer width="100%" height={Math.max(190, 32 * waterfall.length)}>
          <BarChart layout="vertical" data={waterfall}><CartesianGrid strokeDasharray="3 3"/><XAxis type="number" unit=" ms"/><YAxis dataKey="name" type="category" width={112}/>
            <Tooltip/><Bar name="p50 ms" dataKey="p50_latency_ms" fill="#6366f1" isAnimationActive={false}/><Bar name="p95 ms" dataKey="p95_latency_ms" fill="#a16207" isAnimationActive={false}/>
          </BarChart></ResponsiveContainer> : <p>No measured stage timings in this window.</p>}
      </section>
      <section className="usage-agent-grid" aria-label="Agent metrics">{['INTAKE','AGENT_1_PLANNER','AGENT_2_JUDGE','EMBEDDING','STT','NOTICE_COLLECTOR'].map(key => <article className="usage-card" key={key}><h2>{stageLabels[key]}</h2>
        {!data.agents_breakdown.some(row => row.stage === key) && <p>No recorded calls.</p>}
        {data.agents_breakdown.filter(row => row.stage === key).map(row => <div className="usage-model" key={row.provider+row.model_id}>
          <strong>{row.model_id}</strong><p>{row.total_calls} calls · {ms(row.avg_latency_ms)} average · p95 {ms(row.p95_latency_ms)}</p>
          <p>Average tokens {fmt(row.avg_prompt_tokens)} in / {fmt(row.avg_completion_tokens)} out · {money(row.avg_cost_inr)} per call</p>
        </div>)}</article>)}</section>
      <section className="usage-card"><h2>Deterministic safeguards &amp; load</h2>
        <p>Estimated total spend {money(data.total_spend_inr)} · {data.unpriced_events} unpriced observations · {data.total_incidents_processed} incidents</p>
        <div className="usage-agent-grid">{['POLICY_SHIELD','PHOTO_PRECHECK','SLA_WATCHDOG'].map(key => {
          const metric = data.deterministic_savings.find(item => item.stage === key)
          return <article key={key} className="usage-model"><strong>{stageLabels[key]}</strong><p>{metric ? `${metric.runs} runs · ${metric.short_circuits} short-circuits · ${ms(metric.avg_latency_ms)} avg · ₹0 provider spend` : 'No recorded runs.'}</p>
            {metric?.avoided_cost_inr != null && <p>{money(metric.avoided_cost_inr)} estimated avoided cost</p>}</article>
        })}</div>
        {series.length > 0 ? <ResponsiveContainer width="100%" height={220}><AreaChart data={series}><CartesianGrid strokeDasharray="3 3"/><XAxis dataKey="time"/><YAxis yAxisId="calls"/><YAxis yAxisId="tokens" orientation="right"/><Tooltip/>
          <Area yAxisId="calls" name="Observations" dataKey="requests" fill="#c7d2fe" stroke="#4f46e5" isAnimationActive={false}/>
          <Area yAxisId="tokens" name="Known tokens" dataKey="tokens" fill="transparent" stroke="#047857" isAnimationActive={false}/>
        </AreaChart></ResponsiveContainer> : <p>No throughput observations in this window.</p>}
      </section>
    </>}
    <section className="usage-card"><h2>Run explorer</h2>
      <div className="usage-filters"><label>Search ID<input value={search} onChange={e=>setSearch(e.target.value)} placeholder="GRV or INC" maxLength={64}/></label>
        <label>Stage<select value={stage} onChange={e=>setStage(e.target.value)}><option value="">All stages</option>{Object.entries(stageLabels).map(([id,label])=><option key={id} value={id}>{label}</option>)}</select></label>
        <label>Outcome<select value={status} onChange={e=>setStatus(e.target.value)}><option value="">All outcomes</option>{['SUCCESS','ERROR','TIMEOUT','RATE_LIMITED_429','FALLBACK','SHORT_CIRCUIT'].map(item=><option key={item}>{item}</option>)}</select></label>
      </div>
      {runs?.error && <p role="alert">{runs.error}</p>}
      {!runs && <div role="status" aria-label="Loading runs" className="usage-skeleton"/>}
      {runs?.data && (runs.data.runs.length ? <div className="usage-table"><table><thead><tr>{['Run','Policy','Handling','Tokens','Estimated cost','Stage time','Outcome','Trace'].map(x=><th key={x}>{x}</th>)}</tr></thead>
        <tbody>{runs.data.runs.map(row=><tr key={row.id}><td><button onClick={()=>select(row.id)}>{row.id}</button></td><td>{row.policy_version ?? '—'}</td><td>{row.lane ?? '—'}</td>
          <td>{fmt(row.total_tokens)}</td><td>{money(row.total_cost_inr)}</td><td>{ms(row.total_latency_ms)}</td><td>{row.status}</td><td>{trace(row.langfuse_trace_url)}</td></tr>)}</tbody></table></div> : <p>No runs match these filters.</p>)}
    </section>
    <AnimatePresence>{selected && <motion.div className="usage-overlay" initial={{opacity:0}} animate={{opacity:1}} exit={{opacity:0}} onClick={()=>select('')}>
      <motion.aside role="dialog" aria-modal="true" aria-label="Run breakdown" className="usage-drawer" initial={{x:'100%'}} animate={{x:0}} exit={{x:'100%'}} transition={{type:'spring',bounce:0,duration:.35}} onClick={e=>e.stopPropagation()}>
        <header><div><h2>Run breakdown</h2><p>{selected}</p></div><button autoFocus onClick={()=>select('')} aria-label="Close run details"><X size={20}/></button></header>
        {detail?.error && <p role="alert">{detail.error}</p>}
        {!detail && <div className="usage-skeleton" role="status" aria-label="Loading run"/>}
        {!!detail?.data?.events.length && <ResponsiveContainer width="100%" height={Math.min(300, Math.max(110, detail.data.events.length*26))}>
          <BarChart layout="vertical" data={detail.data.events.map(event => ({...event, label: stageLabels[event.stage]}))}>
            <XAxis type="number" unit=" ms"/><YAxis type="category" dataKey="label" width={103}/><Tooltip/>
            <Bar dataKey="latency_ms" name="Stage latency (ms)" fill="#4f46e5" isAnimationActive={false}/>
          </BarChart>
        </ResponsiveContainer>}
        {detail?.data?.events.map(event=><article className="usage-model" key={event.id}><strong>{stageLabels[event.stage]} · {event.status}</strong>
          <p>{event.model_id} · {ms(event.latency_ms)} · {money(event.cost_inr)}</p>
          <p>{fmt(event.prompt_tokens)} input · {fmt(event.cached_tokens)} cached · {fmt(event.completion_tokens)} output{event.audio_seconds != null ? ` · ${fmt(event.audio_seconds)} sec audio` : ''}</p>{trace(event.langfuse_trace_url)}
        </article>)}
      </motion.aside>
    </motion.div>}</AnimatePresence>
  </main></MotionConfig>
}
