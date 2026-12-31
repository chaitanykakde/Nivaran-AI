import Escalations from './Escalations'
import { departmentRoleLabel } from '../lib/officerLabels'
import PolicyUpdates from './PolicyUpdates'
import { type FormEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import { Link, NavLink, Navigate, Route, Routes, useNavigate, useLocation, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Clock3, ExternalLink, Layers3, LockKeyhole, LogOut, ShieldCheck, RefreshCw, Inbox, ListChecks, Bot, CircleAlert, Menu, X, SlidersHorizontal, Bell, FileText, UserRound, MapPin, LoaderCircle } from 'lucide-react'
import { API_BASE } from '../lib/config'
import { useAuth } from '../lib/auth'
import { ApiError, isAuthError } from '../lib/api'
import { useReference } from '../lib/reference'
import LoadMore from '../components/LoadMore'
import { LIST_PAGE_SIZE, usePagedList } from '../lib/usePagedList'
import './incident-desks.css'
import OfficialNotices from './OfficialNotices'
import IncidentLocation from '../components/IncidentLocation'
import CitizenContactDetails from '../components/CitizenContactDetails'
import type { CitizenContact } from '../lib/types'

type Queue = 'human-queue' | 'sensitive-disputes' | 'sla-watchlist' | 'joint-orders' | 'ai-handled' | 'pending-intake'
type OrderStatus = 'PENDING_VERIFICATION' | 'VERIFIED_PASS' | 'REVISION_REQUESTED' | 'ASSIGNED' | 'IN_PROGRESS' | 'PARTIALLY_RESOLVED' | 'WORK_COMPLETED' | 'RETURNED' | 'WAIVED'
type Receipt = { grievance_id: string; status: string; submitted_at?: string }
type Audit = { actor: string; actor_type: string; action: string; reason_code?: string; created_at: string; metadata?: { reason?: string; ai_audit?: { reasoning?: string; model?: string } } }
type ChecklistItem = { id: string; requirement: string; evidence_kind: 'VISUAL' | 'DOCUMENTED' }
type Order = {
  checklist?: ChecklistItem[]; brief_version?: number; planner_photo_required?: boolean; submitted_note?: string
  id: string; incident_code?: string; grievance_ids?: string[]; department_id: string; status: OrderStatus; taluka_id?: string
  instructions: string; due_at: string; latest_submitted_at?: string; is_redacted: boolean; disputed?: boolean; dispute_reason?: string
  joint_work_order_id?: string; proof_required: boolean; proof_ready?: boolean; completion_note?: string; waive_reason?: string
  dependencies?: { department_id: string; status: OrderStatus }[]
  submission_version?: number; rejected_proof_ids?: string[]
  verification_attempts?: number; judge_verdict?: { confidence: number; mismatch_reason?: string; matched_items: string[]; advisory_label: string; verdict?: string; location_match?: string }; sla_alerts?: {tier:string;rule:string}[]
  assigned_crew_note?: string; interim_relief_note?: string; sla_reminded_at?: string
}
type Incident = { recurrence_count?: number; is_chronic_hotspot?: boolean;
  incident_code: string; category?: string; category_id?: string; status: string; priority?: string
  department_id?: string; taluka_id?: string; routing_lane?: string; receipts: Receipt[]
  transfer_count?: number; protected?: boolean; disputed?: boolean; unmapped?: boolean; joint_work_order?: boolean
  sla_deadline: string; latest_submitted_at?: string; sla_days?: number; remaining_hours?: number; historical_department_hours?: number | string
  sla_risk?: string; trace_url?: string; citizen_outcome?: string; audit?: Audit[]; work_orders?: Order[]
  handoff_stage?: string; handoff_since?: string; handoff_delayed?: boolean
  gate_checks?: { intake_confidence?: string; routing_reason_code?: string; precedent_ids?: string[] }[]
}
type Member = Receipt & {
  scrubbed_summary?: string; detected_language?: string; latitude?: number; longitude?: number
  address?: string; nearby_landmark?: string; intake_confidence?: string; dispute_reason?: string
  anon_relay_token?: string; ai_draft?: string; routing_reason_code?: string
  cluster_decision?: string; best_active_cosine?: number; threshold_used?: number; candidate_code?: string
}
type Attachment = { id: string; kind: string; caption?: string }
type Precedent = { grievance_id: string; scrubbed_summary?: string; resolution_text?: string }
type Detail = {
  restricted_review?: boolean
  suggested_department_ids?: string[]
  citizen_contacts?: (CitizenContact & { grievance_id: string })[]
  returned_work?: { reason?: string; department_id?: string; orders: Order[]; attachments: Attachment[] } | null
  related_incidents?: {incident_code:string;status:string;reason_code:string}[]
  direct_resolution?: { proof_required: boolean } | null
  verification_brief?: {expected_solution:string; department_checklists:Record<string,{id:string;requirement:string}[]>}; incident: Incident; members: Member[]; attachments: Attachment[]; precedents: Precedent[]; orders: Order[]; audit: Audit[]; advisory_label: string }
type ThreadMessage = { grievance_id: string; sender_role: string; relay_alias?: string; body: string; created_at: string }
type DeskAction = (data: FormData) => Promise<unknown>
type Dialog = { title: string; submit: string; fields: ReactNode; action: DeskAction }

const queues: { key: Queue; slug: string; label: string }[] = [
  { key: 'human-queue', slug: 'queue', label: 'Human action queue' },
  { key: 'sensitive-disputes', slug: 'sensitive-disputes', label: 'Protected review & disputes' },
  { key: 'sla-watchlist', slug: 'sla-watchlist', label: 'SLA watchlist' },
  { key: 'joint-orders', slug: 'joint-orders', label: 'Joint work orders' },
  { key: 'ai-handled', slug: 'ai-handled', label: 'AI-handled incidents' },
  { key: 'pending-intake', slug: 'pending-intake', label: 'Awaiting routing' },
]
const fmt = (value?: string) => value ? value.toLowerCase().replace(/_/g, ' ').replace(/^./, char => char.toUpperCase()) : '—'
const handoffOwner: Record<string, string> = {
  ROUTING: 'Intake processing', PLANNING: 'Planner', ADDRESSAL_DISPATCH: 'Addressal Officer',
  DEPARTMENT_WORK: 'Assigned department', VERIFICATION: 'Completion Judge', ADDRESSAL_APPROVAL: 'Addressal Officer',
}
const str = (form: FormData, key: string) => String(form.get(key) ?? '').trim()

async function deskApi<T>(token: string, path: string, data?: object | FormData, method = 'POST'): Promise<T> {
  const headers: Record<string, string> = { Authorization: `Bearer ${token}` }
  if (data && !(data instanceof FormData)) headers['Content-Type'] = 'application/json'
  const response = await fetch(`${API_BASE}/api/officer${path}`, {
    headers, method: data ? method : 'GET',
    body: data instanceof FormData ? data : data ? JSON.stringify(data) : undefined,
  })
  const payload = await response.json()
  if (!response.ok) throw new ApiError(response.status, typeof payload.detail === 'string' ? payload.detail : 'Please review the required fields.')
  return payload as T
}

function useDeskData<T>(path: string, autoRefresh = false) {
  const { session, onAuthError } = useAuth()
  const token = session!.token
  const [load, setLoad] = useState(0)
  const [result, setResult] = useState<{ path: string; token: string; value?: T; error?: string }>()
  useEffect(() => {
    if (!path) return
    let active = true
    deskApi<T>(token, path).then(value => { if (active) setResult({ path, token, value }) })
      .catch(err => {
        if (!active) return
        if (isAuthError(err)) onAuthError()
        else setResult({ path, token, error: err.message })
      })
    return () => { active = false }
  }, [token, path, load, onAuthError])
  useEffect(() => {
    if (!autoRefresh) return
    const interval = window.setInterval(() => {
      if (!document.hidden) setLoad(version => version + 1)
    }, 10000)
    return () => window.clearInterval(interval)
  }, [autoRefresh])
  const current = result?.path === path && result.token === token ? result : undefined
  return { token, value: current?.value, error: current?.error, refresh: () => setLoad(version => version + 1) }
}

function Badge({ state }: { state: string }) {
  const tone = /CRITICAL|DISPUTED|HIGH_RISK|BREACHED|REVISION_REQUESTED/.test(state) ? 'rose' : /COMPLETED|CLOSED|CONFIRMED|ON_TRACK/.test(state) ? 'green' : 'indigo'
  const label = state === 'PENDING_VERIFICATION' ? 'Judge reviewing'
    : state === 'REVISION_REQUESTED' ? 'Changes requested' : fmt(state)
  return <span className={`desk-badge desk-${tone}`}>{label}</span>
}

const deadlineDate = new Intl.DateTimeFormat('en-IN', {
  dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata',
})
const isActive = (status: string) => !['RESOLVED', 'RESOLVED_PENDING_ACK', 'CLOSED'].includes(status)
const isActiveOrder = (status: string) => !['VERIFIED_PASS', 'WAIVED', 'WORK_COMPLETED'].includes(status)

function Countdown({ due, days, active = true }: { due: string; days?: number; active?: boolean }) {
  const [now, setNow] = useState(Date.now())
  useEffect(() => {
    if (!active) return
    const timer = setInterval(() => setNow(Date.now()), 30000)
    return () => clearInterval(timer)
  }, [active])
  if (!active) return <span className="desk-muted">SLA complete</span>
  const timestamp = Date.parse(due)
  if (!Number.isFinite(timestamp)) return <span className="desk-muted">No deadline set</span>
  const minutes = Math.floor((timestamp - now) / 60000)
  const absolute = Math.abs(minutes)
  const daysLeft = Math.floor(absolute / 1440)
  const duration = daysLeft ? `${daysLeft}d ${Math.floor(absolute / 60) % 24}h`
    : absolute >= 60 ? `${Math.floor(absolute / 60)}h ${absolute % 60}m` : `${absolute}m`
  return <div className={`desk-deadline ${minutes < 360 ? 'desk-urgent' : ''}`}>
    <strong><Clock3 size={14} aria-hidden="true" />{minutes < 0 ? `${duration} overdue` : `${duration} left`}</strong>
    <time dateTime={due}>{deadlineDate.format(timestamp)} IST</time>
    {days != null && days > 0 && <progress aria-label="SLA time remaining" max={days * 1440} value={Math.max(0, Math.min(days * 1440, minutes))} />}
  </div>
}

type DeskPage = { total: number; next_due?: string; overdue: number }
type DeskSummary = { human: number; protected: number; sla: number; ready: number }

function pagePath(path: string, query: URLSearchParams, offset: number) {
  const params = new URLSearchParams(query)
  params.set('limit', String(LIST_PAGE_SIZE))
  params.set('offset', String(offset))
  return `${path}?${params}`
}

function QueueDeadline({ due, overdue }: { due?: string; overdue: number }) {
  if (!due) return null
  return <aside className="desk-sla-summary" aria-label="SLA deadline summary">
    <div><strong>{overdue ? 'Oldest overdue deadline' : 'Next SLA deadline'}</strong>
      <span>{overdue ? `${overdue} overdue in this view` : 'Active cases in this view'}</span></div>
    <Countdown due={due} />
  </aside>
}

function QueueFilters({ filters, apply, departments, defaultSort, statuses, lookup }: {
  filters: URLSearchParams; apply: (next: URLSearchParams) => void;
  departments?: { department_id: string; department_name: string }[];
  defaultSort: 'newest' | 'deadline'; statuses: string[]; lookup: string;
}) {
  function submit(form: HTMLFormElement) {
    const data = new FormData(form)
    const next = new URLSearchParams()
    for (const [key, value] of data) {
      const normalized = String(value).trim()
      if (normalized && !(key === 'sort' && normalized === defaultSort)) next.set(key, normalized)
    }
    apply(next)
  }
  return <form key={filters.toString()} className="desk-filters desk-card" onSubmit={event => {
    event.preventDefault()
    submit(event.currentTarget)
  }} onChange={event => {
    if (event.target instanceof HTMLSelectElement || (event.target instanceof HTMLInputElement && event.target.type === 'checkbox')) submit(event.currentTarget)
  }}>
    <label>Search<input name="search" defaultValue={filters.get('search') ?? ''} maxLength={100} placeholder={lookup} /></label>
    {departments && <>
      <label>Department<select aria-label="Department" name="department_id" defaultValue={filters.get('department_id') ?? ''}><option value="">All departments</option>{departments.map(dept => <option key={dept.department_id} value={dept.department_id}>{dept.department_name}</option>)}</select></label>
      <label>Priority<select aria-label="Priority" name="priority" defaultValue={filters.get('priority') ?? ''}><option value="">Any priority</option>{['CRITICAL','HIGH','MEDIUM','LOW'].map(priority => <option key={priority} value={priority}>{fmt(priority)}</option>)}</select></label>
    </>}
    <label>Status<select aria-label="Status" name="status" defaultValue={filters.get('status') ?? ''}><option value="">Any status</option>{statuses.map(status => <option key={status} value={status}>{fmt(status)}</option>)}</select></label>
    <label>Sort by<select aria-label="Sort by" name="sort" defaultValue={filters.get('sort') ?? defaultSort}><option value="newest">Newest first</option><option value="deadline">Earliest SLA</option></select></label>
    {departments && <label className="desk-check"><input type="checkbox" name="unmapped_only" value="true" defaultChecked={filters.get('unmapped_only') === 'true'} /> Unmapped</label>}
    <button type="submit">Apply filters</button>
    <button type="button" onClick={event => { event.currentTarget.form?.reset(); apply(new URLSearchParams()) }}>Clear</button>
  </form>
}

function ErrorState({ error }: { error: string }) {
  return <p className="desk-notice desk-rose" role="alert">{error}</p>
}

function ActionDialog({ dialog, onClose, onSuccess }: { dialog: Dialog; onClose: () => void; onSuccess: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const modal = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const element = modal.current
    const previous = document.activeElement
    element?.showModal()
    return () => {
      element?.close()
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus()
    }
  }, [])
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setBusy(true)
    try { await dialog.action(new FormData(e.currentTarget)); onSuccess() }
    catch (ex) { setError(ex instanceof Error ? ex.message : 'Action failed'); setBusy(false) }
  }
  return <dialog ref={modal} className="desk-modal" aria-label={dialog.title}
    onCancel={e => { e.preventDefault(); if (!busy) onClose() }}>
    <form className="desk-dialog" onSubmit={submit} aria-busy={busy}>
      <h2>{dialog.title}</h2>{dialog.fields}{error && <ErrorState error={error} />}
      <div className="desk-actions"><button type="button" onClick={onClose} disabled={busy}>Cancel</button><button className="desk-primary" disabled={busy}>{busy ? 'Saving…' : dialog.submit}</button></div>
    </form>
  </dialog>
}

function TextField({ label, name = 'note', required = true }: { label: string; name?: string; required?: boolean }) {
  return <label className="desk-field">{label}<textarea name={name} rows={3} required={required} minLength={required ? 3 : 0} maxLength={1500} /></label>
}

function DeskLayout({ central }: { central: boolean }) {
  const { session, logout } = useAuth()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [menuOpen,setMenuOpen] = useState(false)
  useEffect(()=>setMenuOpen(false),[pathname])
  const { deptName, talukaName } = useReference()
  const summary = useDeskData<DeskSummary>(central ? '/desk-summary' : '', central)
  const links = central ? queues.map(item => ({
    path: `/addressal/${item.slug}`, label: item.label,
    count: item.key === 'human-queue' ? summary.value?.human : item.key === 'sensitive-disputes' ? summary.value?.protected : item.key === 'sla-watchlist' ? summary.value?.sla : undefined,
  })) : [
    { path: '/resolver/work-orders', label: 'Assigned work orders' },
    { path: '/resolver/disputes', label: 'Reopened disputes' },
    { path: '/resolver/sla', label: 'SLA deadlines' },
  ]
  const navIcons = central ? [Inbox, ShieldCheck, Clock3, Layers3, Bot, ListChecks] : [ListChecks, CircleAlert, Clock3]
  return <div className="desk-shell">
    <aside className="desk-sidebar" data-open={menuOpen}>
      <div className="desk-sidebar-top"><div className="desk-brand"><img src="/nivaran-mark.png" alt="" /><span>Nivaran AI</span></div>
        <button type="button" className="desk-menu-toggle" aria-label="Navigation" aria-expanded={menuOpen} aria-controls="desk-navigation" onClick={()=>setMenuOpen(value=>!value)}>{menuOpen?<X size={20}/>:<Menu size={20}/>}</button>
      </div>
      <div className="desk-role"><strong>{central ? 'Addressal Officer' : departmentRoleLabel(session?.department_level)}</strong>
        <span>{central ? 'Central desk' : deptName(session?.department_id)}</span>
        {!central && session?.taluka_scope && <span className="desk-scope"><LockKeyhole size={13} />{talukaName(session.taluka_scope)}</span>}
      </div>
      <div id="desk-navigation" className="desk-navigation">
        <nav aria-label={central ? 'Addressal navigation' : 'Department navigation'}>
          <h2 className="desk-nav-heading">Work</h2>
          {links.map((link,index) => { const Icon = navIcons[index] ?? Inbox; return <NavLink key={link.path} to={link.path} end><span><Icon size={17} aria-hidden="true"/>{link.label}</span>{'count' in link && link.count != null && <small>{link.count}</small>}</NavLink> })}
          <h2 className="desk-nav-heading">Manage</h2>
          <NavLink to={central ? '/addressal/escalations' : '/resolver/escalations'}><span><Bell size={17} aria-hidden="true"/>Follow-up and deadlines</span></NavLink>
          <NavLink to={central ? '/addressal/official-notices' : '/resolver/official-notices'}><span><FileText size={17} aria-hidden="true"/>Official notices</span></NavLink>
          {central && <NavLink to="/addressal/hotspots"><span><MapPin size={17} aria-hidden="true"/>Recurring hotspots</span></NavLink>}
          {central && <NavLink to="/addressal/policies"><span><SlidersHorizontal size={17} aria-hidden="true"/>Policy updates</span></NavLink>}
        </nav>
        <div className="desk-account-actions"><span className="desk-account-name">{session?.username}</span>
          <Link to="/accounts"><UserRound size={16} aria-hidden="true"/>Switch account</Link>
          <button className="desk-logout" onClick={() => { logout(); navigate('/accounts', { replace: true }) }}><LogOut size={16} aria-hidden="true"/>Sign out</button>
        </div>
      </div>
    </aside>
    <main className="desk-main">
      <Routes>
        {central ? <>
          {queues.map(q => <Route key={q.key} path={`/addressal/${q.slug}`} element={<CentralQueue key={q.key} queue={q.key} title={q.label} summary={summary.value} />} />)}
          <Route path="/addressal/incidents/:code" element={<IncidentWorkspace />} />
          <Route path="/addressal/escalations" element={<Escalations />} />
          <Route path="/addressal/hotspots" element={<Hotspots />} />
          <Route path="/addressal/policies" element={<PolicyUpdates />} />
          <Route path="/addressal/official-notices" element={<OfficialNotices />} />
          <Route path="*" element={<Navigate to="/addressal/queue" replace />} />
        </> : <>
          <Route path="/resolver/escalations" element={<><JudgeRevisionInbox/><Escalations /></>} />
          <Route path="/resolver/work-orders" element={<ResolverQueue key="all" filter="all" title="Assigned work orders" />} />
          <Route path="/resolver/disputes" element={<ResolverQueue key="disputed" filter="disputed" title="Reopened disputes" />} />
          <Route path="/resolver/sla" element={<ResolverQueue key="sla" filter="sla_at_risk" title="Department SLA deadlines" />} />
          <Route path="/resolver/official-notices" element={<OfficialNotices />} />
          <Route path="/resolver/work-orders/:id" element={<ResolverWorkspace />} />
          <Route path="*" element={<Navigate to="/resolver/work-orders" replace />} />
        </>}
      </Routes>
    </main>
  </div>
}

export default DeskLayout

type Hotspot = {
  incident_code: string; category: string; locality: string | null; taluka_name: string | null
  recurrence_count: number; latitude: number | null; longitude: number | null; map_precision: string | null
  uncertainty: string | null
  cases: { incident_code: string; resolved_at: string; locality: string | null }[]
}

type ReportedIncident = {
  incident_code: string; status: string; category: string
  locality: string | null; taluka_name: string | null
  latitude: number | null; longitude: number | null
  complaint_count: number
  complaints: { grievance_id: string; submitted_at: string }[]
}

function MostReported({ incidents }: { incidents: ReportedIncident[] }) {
  const [selected, setSelected] = useState<string>()
  const focus = incidents.find(item => item.incident_code === selected) ?? incidents[0]
  if (!focus) return <p className="desk-card desk-muted">No open incidents have two or more grouped complaints.</p>
  const place = focus.locality || focus.taluka_name
  const { latitude: lat, longitude: lng } = focus
  const map = lat != null && lng != null ? 'https://www.openstreetmap.org/export/embed.html?' +
    new URLSearchParams({ bbox: [lng-.012, lat-.008, lng+.012, lat+.008].join(','), layer: 'mapnik', marker: `${lat},${lng}` }) : undefined

  return <div className="desk-reported-grid">
    <section className="desk-card desk-reported-ranking" aria-label="Incidents ranked by complaint count">
      <h3>Incident ranking</h3>
      <ol>{incidents.map((item, index) => <li key={item.incident_code}>
        <button type="button" aria-pressed={item.incident_code === focus.incident_code}
          onClick={() => setSelected(item.incident_code)}>
          <span className="desk-reported-rank">{index + 1}</span>
          <span className="desk-reported-row-label"><strong>{item.category}</strong>
            <span>{item.locality || item.taluka_name || 'Location unavailable'}</span>
            <code>{item.incident_code}</code>
          </span>
          <span className="desk-reported-count"><strong>{item.complaint_count}</strong><span>reports</span></span>
        </button>
      </li>)}</ol>
    </section>
    <article className="desk-card desk-reported-detail" aria-label={`Details for ${focus.incident_code}`}>
      <header className="desk-reported-detail-head">
        <div><code>{focus.incident_code}</code><h3>{focus.category}</h3>
          {place && <p><MapPin size={15} aria-hidden="true"/>{place}</p>}
        </div>
        <Badge state={focus.status}/>
      </header>
      {map ? <figure className="desk-reported-map">
        <iframe key={focus.incident_code} title={`Shared map pin for ${focus.incident_code}`}
          src={map} loading="lazy" referrerPolicy="no-referrer"/>
        <figcaption><MapPin size={14} aria-hidden="true"/> Approximate incident location</figcaption>
      </figure> : <div className="desk-reported-no-pin"><MapPin size={20} aria-hidden="true"/>
        <span>No map pin was recorded for this incident.</span></div>}
      <div className="desk-reported-receipts">
        <div className="desk-row"><h3>Grouped complaints</h3><span>{focus.complaint_count} reports</span></div>
        <ul>{focus.complaints.map(item => <li key={item.grievance_id}>
          <code>{item.grievance_id}</code>
          <time dateTime={item.submitted_at}>{deadlineDate.format(Date.parse(item.submitted_at))} IST</time>
        </li>)}</ul>
        <Link className="desk-button" to={`/addressal/incidents/${focus.incident_code}`}>Open incident <ArrowRight size={15}/></Link>
      </div>
    </article>
  </div>
}

function Hotspots() {
  const recurring = usePagedList('hotspots', async (token, offset) => {
    const data = await deskApi<{ hotspots: Hotspot[]; total: number }>(token, pagePath('/hotspots', new URLSearchParams(), offset))
    return { rows: data.hotspots, total: data.total, meta: undefined }
  }, item => item.incident_code)
  const reported = usePagedList('most-reported', async (token, offset) => {
    const data = await deskApi<{ incidents: ReportedIncident[]; total: number }>(token, pagePath('/hotspots/most-reported', new URLSearchParams(), offset))
    return { rows: data.incidents, total: data.total, meta: undefined }
  }, item => item.incident_code, true)
  const { rows, error, refresh } = recurring
  const [selected, setSelected] = useState<string>()
  const focus = rows.find(item => item.incident_code === selected) ?? rows[0]
  let map: string | undefined
  if (focus && focus.latitude != null && focus.longitude != null) {
    const { latitude: lat, longitude: lng } = focus
    map = 'https://www.openstreetmap.org/export/embed.html?' +
      new URLSearchParams({ bbox: [lng-.04, lat-.025, lng+.04, lat+.025].join(','), layer: 'mapnik', marker: `${lat},${lng}` })
  }
  return <><div className="desk-heading"><h1>Incident hotspots</h1>
    <button onClick={() => { refresh(); reported.refresh() }}><RefreshCw size={15} aria-hidden="true"/> Refresh</button></div>
    <section className="desk-hotspot-section" aria-labelledby="desk-most-reported">
      <header><h2 id="desk-most-reported">Most reported open incidents</h2>
        <p>Open incidents with at least two complaints, ranked by number of reports.</p></header>
      {reported.error && !reported.rows.length && <ErrorState error={reported.error}/>}
      {reported.loading && !reported.rows.length && !reported.error && <p role="status">Loading most reported incidents…</p>}
      {(reported.rows.length > 0 || (!reported.loading && !reported.error)) && <MostReported incidents={reported.rows}/>}
      <LoadMore shown={reported.rows.length} total={reported.total} loading={reported.loading} more={reported.more}
        error={reported.rows.length ? reported.error : undefined}/>
    </section>
    <section className="desk-hotspot-section" aria-labelledby="desk-recurring-hotspots">
    <header><h2 id="desk-recurring-hotspots">Recurring hotspots</h2>
      <p>Places with similar incidents that returned after earlier resolutions.</p></header>
    {error && !rows.length && <ErrorState error={error} />}
    {recurring.loading && !rows.length && !error && <p role="status">Loading hotspots…</p>}
    {!recurring.loading && !error && !rows.length && <p className="desk-card">No recurring hotspots have been identified yet.</p>}
    {focus && <div className="desk-hotspot-grid">
      <section className="desk-card">
        <h2>{focus.locality || focus.taluka_name || 'Location unavailable'}</h2>
        <p>{focus.category} · {focus.recurrence_count} prior incidents</p>
        {map && <div className="desk-site-map"><iframe title={`Hotspot map for ${focus.locality || focus.taluka_name}`} src={map} loading="lazy" referrerPolicy="no-referrer" /></div>}
        {focus.map_precision && <p className="desk-muted">{focus.map_precision}</p>}
        <p>{focus.uncertainty || 'Repeated incidents suggest an issue may be recurring. Inspect the location before deciding on a root cause.'}</p>
        <p>Suggested next step: inspect the affected area and compare the earlier repair records.</p>
        <Link className="desk-button" to={`/addressal/incidents/${focus.incident_code}`}>Open current incident <ArrowRight size={15}/></Link>
        <h3>Earlier incidents</h3>
        {focus.cases.map(item => <div key={item.incident_code} className="desk-small-row">
          <Link to={`/addressal/incidents/${item.incident_code}`}>{item.incident_code}</Link><span>{item.locality || focus.taluka_name}</span>
          <span>{new Date(item.resolved_at).toLocaleDateString()}</span>
        </div>)}
        {!focus.cases.length && <p className="desk-muted">Citations are unavailable for this record.</p>}
      </section>
      <section className="desk-card desk-hotspot-list" aria-label="Detected hotspots">
        <h2>Detected hotspots</h2>
        {rows.map(item => <button key={item.incident_code} aria-pressed={item.incident_code===focus.incident_code}
          onClick={()=>setSelected(item.incident_code)}><strong>{item.locality || item.taluka_name || item.incident_code}</strong>
          <span>{item.category} · {item.recurrence_count} prior incidents</span></button>)}
      </section>
    </div>}
    <LoadMore shown={rows.length} total={recurring.total} loading={recurring.loading} more={recurring.more} error={rows.length ? error : undefined}/>
    </section>
  </>
}

function UrgentDrafts() {
  const { value, error } = useDeskData<{ drafts: { draft_id: string; status: string; urgency: string; citizen_activity_at: string; reminded: boolean }[] }>('/urgent-drafts')
  return <section className="desk-card" aria-label="Urgent drafts awaiting citizen">
    <h2>Urgent drafts awaiting citizen</h2>
    {error && <ErrorState error={error} />}
    {!value && !error && <p role="status">Loading urgent drafts…</p>}
    {value && !value.drafts.length && <p>No urgent drafts are waiting for a reply.</p>}
    {value?.drafts.map(draft => <div className="desk-small-row" key={draft.draft_id}>
      <code>{draft.draft_id}</code><Badge state={draft.urgency}/><span>{fmt(draft.status)}</span>
      <span>{draft.reminded ? 'Reminder delivered' : 'Reminder pending'}</span>
    </div>)}
  </section>
}

function CentralQueue({ queue, title, summary }: { queue: Queue; title: string; summary?: DeskSummary }) {
  const { departments, deptName, talukaName } = useReference()
  const [filters, setFilters] = useSearchParams()
  const [notice, setNotice] = useState('')
  const [takeover, setTakeover] = useState<Incident>()
  const query = new URLSearchParams(filters)
  const token = useAuth().session!.token
  const paged = usePagedList(`incidents:${queue}:${query}`, async (auth, offset) => {
    const result = await deskApi<DeskPage & { incidents: Incident[]; breached: number; critical: number; high_risk: number; watch: number }>(
      auth, pagePath(`/incidents/${queue}`, query, offset))
    return { rows: result.incidents, total: result.total, meta: result }
  }, row => row.incident_code, true)
  const { rows, error, loading, refresh } = paged
  const views = [
    ['Active human incidents', summary?.human, '/addressal/queue'],
    ['Pending department review', summary?.ready, '/addressal/queue?status=READY_FOR_CENTRAL_APPROVAL'],
    ['Protected review & disputes', summary?.protected, '/addressal/sensitive-disputes'],
    ['SLA at risk', summary?.sla, '/addressal/sla-watchlist'],
  ] as const
  return <>
    <div className="desk-heading"><h1>{title}</h1><button onClick={refresh}><RefreshCw size={15} aria-hidden="true"/> Refresh</button></div>
    {queue === 'pending-intake' && <><p className="desk-muted">Filed cases waiting for enrichment or lane assignment.</p><UrgentDrafts /></>}
    {queue === 'sensitive-disputes' && <div className="desk-notice desk-shield"><ShieldCheck size={22} /><div><strong>Protected review</strong><div>Open a case to review the complaint, evidence and next action. Department assignments are redacted.</div></div></div>}
    {queue === 'human-queue' && <div className="desk-kpis">{views.map(([label, count, to]) => <Link className="desk-card" key={label} to={to}><span>{label}</span><strong>{count ?? '—'}</strong></Link>)}</div>}
    {queue === 'sla-watchlist' && <div className="desk-kpis">{(['breached','critical','high_risk','watch'] as const).map(t => <div className="desk-card" key={t}><Badge state={t.toUpperCase()}/><strong>{paged.meta?.[t] ?? '—'}</strong></div>)}</div>}
    {paged.meta && <QueueDeadline due={paged.meta.next_due} overdue={paged.meta.overdue} />}
    <QueueFilters filters={filters} apply={setFilters} departments={departments} defaultSort={queue === 'sla-watchlist' ? 'deadline' : 'newest'}
      lookup="#INC, #GRV or area" statuses={['OPEN','IN_REVIEW','WAITING_ON_DEPT','PARTIALLY_RESOLVED','WORK_COMPLETED','READY_FOR_CENTRAL_APPROVAL','REOPENED','RESOLVED_PENDING_ACK','RESOLVED','CLOSED']} />
    {error && !rows.length && <ErrorState error={error} />}
    {loading && !rows.length && !error && <p role="status">Loading incidents…</p>}
    {!loading && !error && !rows.length && <p className="desk-card">No incidents match this view.</p>}
    {notice && <p role="status" className="desk-notice">{notice}</p>}
    {!!rows.length && <section className="desk-queue" aria-label={title}>
      <div className="desk-queue-columns" aria-hidden="true"><span>Incident</span><span>Status</span><span>Deadline</span><span /></div>
      {rows.map(i => <article className="desk-queue-item" key={i.incident_code}>
        <div className="desk-queue-columns">
          <div className="desk-queue-identity"><strong className="desk-id">{i.incident_code}</strong>
            {i.receipts[0] && <span className="desk-queue-receipt"><code>{i.receipts[0].grievance_id}</code>{i.receipts.length > 1 && ` · ${i.receipts.length - 1} more`}</span>}
            <span>{[i.category, talukaName(i.taluka_id)].filter(Boolean).join(' · ')}</span>
            <span>{i.joint_work_order ? 'District coordination' : deptName(i.department_id)}</span>
            {i.latest_submitted_at && <time dateTime={i.latest_submitted_at}>Filed {deadlineDate.format(Date.parse(i.latest_submitted_at))} IST</time>}
          </div>
          <div>{queue === 'sensitive-disputes' && i.protected && <Badge state="PROTECTED" />}<Badge state={queue === 'sla-watchlist' ? (i.handoff_delayed && i.sla_risk === 'ON_TRACK' ? 'HANDOFF_DELAY' : i.sla_risk ?? i.status) : i.status} />
            {i.handoff_delayed && <p className="desk-muted">{fmt(i.handoff_stage)} delayed</p>}</div>
          <Countdown due={i.sla_deadline} days={i.sla_days} active={isActive(i.status)} />
          <Link className="desk-button desk-queue-action" to={`/addressal/incidents/${i.incident_code}`}>Open incident <ArrowRight size={15} /></Link>
        </div>
        <details className="desk-queue-details"><summary>Related work and receipts</summary>
      {i.is_chronic_hotspot && <p>{i.recurrence_count} recent recurrences</p>}
      {queue === 'sla-watchlist' && <button onClick={() => deskApi(token,`/incidents/${i.incident_code}/sla-reminder`, {}).then(() => setNotice(`Escalation reminder recorded for ${i.incident_code}.`)).catch(e => setNotice(e.message))}>Send escalation reminder</button>}
      {queue === 'sla-watchlist' && <p>SLA limit {i.sla_days ?? '—'} days · Historical department average {i.historical_department_hours == null ? 'unavailable' : `${Number(i.historical_department_hours).toFixed(1)}h`}</p>}
      {i.work_orders && <div className="desk-actions">{i.work_orders.map(w => <span className="desk-badge desk-indigo" key={w.id}>{deptName(w.department_id)} · {fmt(w.status)}</span>)}<span className="desk-muted">{i.work_orders.filter(w => !['WORK_COMPLETED','WAIVED','VERIFIED_PASS'].includes(w.status)).length} remaining</span></div>}
      {queue === 'ai-handled' && <>
        {['OPEN','IN_REVIEW','WAITING_ON_DEPT','WORK_COMPLETED','READY_FOR_CENTRAL_APPROVAL'].includes(i.status) && <button onClick={() => setTakeover(i)}>Take over to human queue</button>}
        <p>Citizen outcome <Badge state={i.citizen_outcome ?? 'PENDING'} /> {i.trace_url && <a href={i.trace_url} target="_blank" rel="noreferrer">View live AI trace ↗</a>}</p>
        {i.gate_checks?.map((g,j)=><p key={j} className="desk-muted">{fmt(g.routing_reason_code)} · Confidence {fmt(g.intake_confidence)} · {g.precedent_ids?.length ?? 0} precedents</p>)}
        {i.audit && <details><summary>AI actions ({i.audit.length})</summary><AuditTimeline entries={i.audit} /></details>}
      </>}
      <p>{i.receipts.length} citizen receipts</p>
      {i.receipts.map(g => <div className="desk-small-row" key={g.grievance_id}><code>{g.grievance_id}</code><Badge state={g.status} /></div>)}
      </details>
    </article>)}
    </section>}
    <LoadMore shown={rows.length} total={paged.total} loading={loading} more={paged.more} error={rows.length ? error : undefined}/>
    {takeover && <ActionDialog dialog={{
      title: `Take over ${takeover.incident_code}`, submit: 'Move to human queue',
      fields: <TextField label="Reason for takeover" />,
      action: f => deskApi(token, `/incidents/${takeover.incident_code}/takeover`, {reason: str(f, 'note')}),
    }} onClose={() => setTakeover(undefined)} onSuccess={() => { setTakeover(undefined); setNotice('Incident moved to the Human Action Queue.'); refresh() }} />}
  </>
}

function AuditTimeline({ entries }: { entries: Audit[] }) {
  return <ol className="desk-audit">{entries.map((entry,i) => <li key={`${entry.created_at}-${i}`}>
    <Badge state={entry.actor} /><strong>{fmt(entry.action.replace(/\./g, ' '))}</strong><time>{new Date(entry.created_at).toLocaleString()}</time>
    {entry.metadata?.ai_audit?.reasoning && <p>{entry.metadata.ai_audit.reasoning}</p>}
    {entry.metadata?.reason && <p>{entry.metadata.reason}</p>}
  </li>)}</ol>
}

function Photo({ image, token }: { image: Attachment; token: string }) {
  const [url,setUrl]=useState('')
  const [failed,setFailed]=useState(false)
  useEffect(()=>{
    let href=''
    let active=true
    fetch(`${API_BASE}/api/attachments/${image.id}`,{headers:{Authorization:`Bearer ${token}`}})
      .then(r=>{if(!r.ok)throw new Error();return r.blob()})
      .then(blob=>{if(active){href=URL.createObjectURL(blob);setUrl(href)}})
      .catch(()=>{if(active)setFailed(true)})
    return ()=>{active=false;if(href)URL.revokeObjectURL(href)}
  },[image.id,token])
  return <figure>{url ? <a href={url} target="_blank" rel="noreferrer"><img src={url} alt={image.caption || fmt(image.kind)} /></a> : <span>{failed?'Photo unavailable':'Loading photo…'}</span>}
    {image.caption && <figcaption>{image.caption}</figcaption>}</figure>
}

function Evidence({ data, token, orderId }: { data: Detail; token: string; orderId?: string }) {
  const g=data.members[0]
  const gps=g?.latitude!=null && g?.longitude!=null
  const rejected = new Set(orderId ? data.orders[0]?.rejected_proof_ids : [])
  const rejectedPhotos = data.attachments.filter(a => a.kind === 'resolution_proof' && rejected.has(a.id))
  return <div className="desk-card">
    <h2>Overview & evidence</h2>
    <p>{g?.scrubbed_summary || data.orders[0]?.instructions || 'No complaint text available.'}</p>
    {g?.detected_language && <Badge state={g.detected_language.toUpperCase()} />}
    <IncidentLocation site={g} protectedCase={data.incident.protected || data.orders.some(order => order.is_redacted)}
      pinLookup={gps ? { token, path: `/incidents/${data.incident.incident_code}/pin-address${orderId ? `?work_order_id=${orderId}` : ''}` } : undefined} />
    {g && <div className="desk-notice"><div><strong>{data.advisory_label}</strong><p>{g.ai_draft || fmt(g.routing_reason_code)} · Confidence {fmt(g.intake_confidence)}</p></div></div>}
    <div className="desk-split">
      {(['citizen','resolution_proof'] as const).map(kind => {
        const photos = data.attachments.filter(a => a.kind === kind && !rejected.has(a.id))
        return <section key={kind}><h3>{kind === 'citizen' ? 'Before photos' : 'After-repair proof'}</h3>
          {photos.length ? <div className="desk-photos">{photos.map(a => <Photo key={a.id} image={a} token={token}/>)}</div>
            : <p className="desk-muted">No photo available.</p>}
        </section>
      })}
    </div>
    {!!rejectedPhotos.length && <details className="desk-secondary-task">
      <summary>Previous submissions · {rejectedPhotos.length} returned {rejectedPhotos.length === 1 ? 'photo' : 'photos'}</summary>
      <p className="desk-muted">Photos from returned submissions are kept here for reference.</p>
      <div className="desk-photos">{rejectedPhotos.map(a => <Photo key={a.id} image={a} token={token}/>)}</div>
    </details>}
  </div>
}

function Precedents({ data }: { data: Detail }) {
  return <section className="desk-card"><h2>Resolved precedents</h2>{!data.precedents.length && <p className="desk-muted">No resolved precedents available.</p>}
    {data.precedents.map(p=><div className="desk-small-row" key={p.grievance_id}><code>{p.grievance_id}</code><div>{p.scrubbed_summary}<p className="desk-muted">{p.resolution_text}</p></div></div>)}
  </section>
}

function Thread({ data, token, orderId }: { data: Detail; token: string; orderId?: string }) {
  const path=`/incidents/${data.incident.incident_code}/messages`
  const { value, error, refresh }=useDeskData<{messages:ThreadMessage[]}>(path+(orderId?`?work_order_id=${orderId}`:''))
  const [failure,setFailure]=useState('')
  async function send(e:FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form=e.currentTarget
    const fields=new FormData(form)
    try {
      await deskApi(token,path,{grievance_id:str(fields,'receipt'),body:str(fields,'note'),work_order_id:orderId})
      form.reset()
      setFailure('')
      refresh()
    } catch (err) {setFailure(err instanceof Error?err.message:'Could not send')}
  }
  return <section className="desk-card"><h2>Citizen clarification</h2>
    {(error||failure) && <ErrorState error={error||failure} />}
    {value?.messages.map((m,i)=><div className="desk-small-row" key={`${m.created_at}-${i}`}><code>{m.relay_alias || m.grievance_id}</code><div>{m.body}<p className="desk-muted">{fmt(m.sender_role)}</p></div></div>)}
    <form onSubmit={send}><label className="desk-field">Citizen receipt<select name="receipt" required>{data.incident.receipts.map(g=><option key={g.grievance_id}>{g.grievance_id}</option>)}</select></label>
      <TextField label="Clarification question" /><button className="desk-primary">Send to case thread</button></form>
  </section>
}

function JointTeams({ departments, assigned, suggested }: {
  departments: { department_id: string; department_name: string }[]
  assigned: Set<string>; suggested: Set<string>
}) {
  const [selected, setSelected] = useState(() => [...suggested].filter(id => !assigned.has(id)))
  return <fieldset className="desk-joint-picker"><legend>Executing departments</legend>
    {departments.filter(department => department.department_id !== 'D020').map(department => {
      const id = department.department_id
      const active = assigned.has(id)
      const checked = selected.includes(id)
      return <div key={id}>
        <label className="desk-check">
          <input type="checkbox" name="department" value={id} checked={active || checked} disabled={active}
            onChange={event => setSelected(current => event.target.checked ? [...current, id] : current.filter(team => team !== id))} />
          {department.department_name}
          {(active || suggested.has(id)) && <small>{active ? 'Already assigned' : 'Suggested'}</small>}
        </label>
        {checked && <label className="desk-field">What should {department.department_name} verify?
          <textarea name={`instruction-${id}`} minLength={3} maxLength={1500} required />
        </label>}
      </div>
    })}
  </fieldset>
}

function IncidentWorkspace() {
  const { code }=useParams()
  const path=`/incidents/${code}`
  const { value:data, error, token, refresh }=useDeskData<Detail>(path + "?review_summary=true", true)
  const { departments, talukas, categories, deptName }=useReference()
  const [tab,setTab]=useState('Overview & evidence')
  const [dialog,setDialog]=useState<Dialog>()
  const [notice,setNotice]=useState('')
  if (error) return <ErrorState error={error}/>
  if (!data) return <p role="status">Loading incident…</p>
  const i=data.incident
  const centralReview=['OPEN','IN_REVIEW','REOPENED'].includes(i.status) && i.routing_lane==='HUMAN_QUEUE'
  const canApprove=['WAITING_ON_DEPT','WORK_COMPLETED','READY_FOR_CENTRAL_APPROVAL'].includes(i.status) && data.orders.length>0 &&
    data.orders.every(w=>['WORK_COMPLETED','WAIVED','VERIFIED_PASS'].includes(w.status))
  const action=(name:string,title:string,submit:string,fields:ReactNode,body:(f:FormData)=>object | FormData,method='POST')=>
    setDialog({title,submit,fields,action:f=>deskApi(token,`${path}/${name}`,body(f),method)})
  if (data.restricted_review) return <>
    <Link className="desk-back" to="/addressal/sensitive-disputes"><ArrowLeft size={16}/> Protected review queue</Link>
    <header className="desk-workspace-heading desk-row">
      <div><p className="desk-case-reference">{i.incident_code}</p><h1>Protected complaint</h1></div>
      <div className="desk-actions"><Badge state={i.status}/><Countdown due={i.sla_deadline}/></div>
    </header>
    <section className="desk-card">
      <h2>Linked grievances</h2>
      {i.receipts.map(receipt => <div className="desk-small-row" key={receipt.grievance_id}>
        <code>{receipt.grievance_id}</code><Badge state={receipt.status} />
      </div>)}
      <p>{centralReview ? 'Awaiting Addressal assignment. You can send a redacted work order to District Coordination.' : 'Check the status above for the current stage.'}</p>
      <p className="desk-muted">A designated reviewer can open the case evidence.</p>
      {centralReview && <button className="desk-primary" onClick={()=>
        action('dispatch','Send to District Coordination','Send protected assignment',
          <p>This sends a redacted work order to the coordination desk.</p>,
          ()=>({department_id:'D020',instructions:'Review the protected complaint.',is_redacted:true}))
      }>Send to District Coordination</button>}
    </section>
    {dialog && <ActionDialog dialog={dialog} onClose={()=>setDialog(undefined)} onSuccess={()=>{
      setDialog(undefined); refresh()
    }}/>}
  </>
  const deptField=()=><label className="desk-field">Department<select name="department" required defaultValue={i.department_id==='D020'?'':i.department_id}>
    <option value="" disabled>Select a department</option>
    {departments.filter(d=>d.department_id!=='D020').map(d=><option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
  </select></label>
  const assigned = new Set(data.orders.map(order => order.department_id))
  const suggested = new Set(data.suggested_department_ids ?? [])
  const isJointIntake = suggested.size > 1 || i.joint_work_order
  const canExtend = i.routing_lane === 'HUMAN_QUEUE' && assigned.size > 0
    && ['WAITING_ON_DEPT','PARTIALLY_RESOLVED','IN_REVIEW','REOPENED'].includes(i.status)
  const jointAssignment = () => action('joint-work-order',
    assigned.size ? 'Add departments to this incident' : 'Assign multiple departments',
    assigned.size ? 'Add selected departments' : 'Dispatch joint work order',
    <><JointTeams departments={departments} assigned={assigned} suggested={suggested} />
      <TextField label="Shared incident instructions" /></>,
    form => {
      const teams = form.getAll('department').map(String)
      if (!teams.length) throw Error('Select at least one new department.')
      return { departments: teams, instructions: str(form,'note'),
        department_instructions: Object.fromEntries(teams.map(id => [id, str(form, `instruction-${id}`)])) }
    })

  return <>
    <Link className="desk-back" to={i.protected || i.disputed ? "/addressal/sensitive-disputes" : "/addressal/queue"}><ArrowLeft size={16}/> Back to queue</Link>
    <header className="desk-workspace-heading desk-row">
      <div><p className="desk-case-reference">{i.incident_code}</p><h1>{i.category || 'Incident'}</h1><p>{deptName(i.department_id)}</p></div>
      <div className="desk-actions"><Badge state={i.status}/><Countdown due={i.sla_deadline} days={i.sla_days}/></div>
    </header>
    {!!data.related_incidents?.some(item => ['CANDIDATE_RELATED', 'POSSIBLE_DUPLICATE'].includes(item.reason_code)) &&
      <section className="desk-notice">
        <div><strong>Possible duplicate reports</strong><p>Check whether they refer to the same location before confirming.</p></div>
        {data.related_incidents.filter(item => ['CANDIDATE_RELATED', 'POSSIBLE_DUPLICATE'].includes(item.reason_code)).map(item =>
          <div className="desk-actions" key={item.incident_code}>
            <Link className="desk-button" to={`/addressal/incidents/${item.incident_code}`}>Review {item.incident_code}</Link>
            <button onClick={() => action('related-incidents','Confirm related incident','Confirm relation',
              <TextField label="How did you verify these are related?"/>,
              form => ({ incident_code: item.incident_code, reason: str(form,'note') }))}>Confirm related</button>
          </div>)}
      </section>}
    {notice && <p role="status" className="desk-notice desk-green">{notice}</p>}
    {i.handoff_delayed && <div className="desk-notice">
      <CircleAlert size={18}/><div><strong>{fmt(i.handoff_stage)} delayed</strong>
        {i.handoff_since && <p>{handoffOwner[i.handoff_stage ?? '']} · Waiting since {deadlineDate.format(Date.parse(i.handoff_since))} IST</p>}</div>
      {['ROUTING','PLANNING','VERIFICATION'].includes(i.handoff_stage ?? '') &&
        <button onClick={()=>action('retry-handoff','Retry delayed handoff','Retry processing',
          <TextField label="Reason for retry"/>,f=>({reason:str(f,'note')}))}>Retry processing</button>}
      {i.handoff_stage === 'VERIFICATION' &&
        <button onClick={()=>action('review-delayed-verification','Move overdue verification to officer review',
          'Move to officer review',<TextField label="Reason for moving to officer review"/>,f=>({reason:str(f,'note')}))}>
          Review submission manually
        </button>}
    </div>}
    {i.routing_lane==='HUMAN_QUEUE' && data.orders.filter(w=>['ASSIGNED','IN_PROGRESS','PARTIALLY_RESOLVED','REVISION_REQUESTED','RETURNED'].includes(w.status)).map(w=><section className="desk-notice" key={w.id}><p>{deptName(w.department_id)} · {fmt(w.status)}</p><button onClick={()=>action(`tasks/${w.id}/reassign`,'Choose the right team for this task','Reassign this task',<>{deptField()}<TextField label="Why does this task need a different team?"/></>,f=>({department_id:str(f,'department'),reason:str(f,'note')}))}>Reassign this task</button></section>)}
    <div className="desk-actions desk-toolbar">
      {(centralReview && !data.orders.length || canExtend) && <button className={isJointIntake || canExtend ? 'desk-primary' : 'desk-button'} onClick={jointAssignment}>{canExtend ? 'Add departments' : 'Assign multiple departments'}</button>}
      {centralReview && !data.orders.length && <button className={isJointIntake ? 'desk-button' : 'desk-primary'} onClick={()=>action('dispatch','Issue department work order','Dispatch',<>{deptField()}<TextField label="Field instructions"/><label className="desk-check"><input type="checkbox" name="redacted" defaultChecked={i.protected}/> Redacted task</label></>,f=>({department_id:str(f,'department'),instructions:str(f,'note'),is_redacted:f.has('redacted')}))}>Assign department</button>}
      {i.trace_url && <a className="desk-button" href={i.trace_url} target="_blank" rel="noreferrer">View live AI trace <ExternalLink size={14}/></a>}
      {i.routing_lane==='AI_LANE' && ['OPEN','IN_REVIEW','WAITING_ON_DEPT','WORK_COMPLETED','READY_FOR_CENTRAL_APPROVAL'].includes(i.status) && <button onClick={()=>action('takeover','Take over incident','Move to human queue',<TextField label="Reason"/>,f=>({reason:str(f,'note')}))}>Take over to human queue</button>}
      {!data.orders.length && i.routing_lane==='HUMAN_QUEUE' && !['RESOLVED_PENDING_ACK','RESOLVED','CLOSED'].includes(i.status) && <button onClick={()=>action('transfer','Transfer department','Return to central review',<>{deptField()}<TextField label="Transfer reason"/></>,f=>({department_id:str(f,'department'),reason:str(f,'note')}))}>Transfer department · {i.transfer_count ?? 0}/2</button>}
      {i.remaining_hours!=null && i.remaining_hours>0 && i.sla_risk!=='ON_TRACK' && !['RESOLVED_PENDING_ACK','RESOLVED','CLOSED'].includes(i.status) &&
        <button onClick={()=>deskApi(token,`${path}/sla-reminder`,{}).then(()=>setNotice('Escalation reminder recorded in the audit.')).catch(e=>setNotice(e.message))}>Send escalation reminder</button>}
      {['RESOLVED_PENDING_ACK','RESOLVED','CLOSED','READY_FOR_CENTRAL_APPROVAL'].includes(i.status) &&
        <button onClick={()=>action('reopen-resolution','Reopen incident for correction','Reopen incident',
          <TextField label="Reason for reopening"/>,f=>({reason:str(f,'note')}))}>Reopen for correction</button>}
      {data.direct_resolution && <button onClick={()=>action('resolve-direct','Resolve as Addressal Officer','Send to citizen',
        <><p>The citizen can confirm the resolution or dispute it.</p>
          <label className="desk-field">Reason for resolving directly<textarea name="reason" required minLength={3} maxLength={1500}/></label>
          <label className="desk-field">Resolution for the citizen<textarea name="completion_note" required minLength={3} maxLength={1500}/></label>
          <label className="desk-field">After-repair photo {data.direct_resolution?.proof_required ? '(required)' : '(optional)'}
            <input type="file" name="file" accept="image/jpeg,image/png,image/webp" required={data.direct_resolution?.proof_required}/>
          </label></>, f=>{
            const file=f.get('file')
            if (file instanceof File && !file.size) f.delete('file')
            return f
          })}>Resolve and send to citizen</button>}
      {canApprove && <button className="desk-primary" onClick={()=>action('approve-resolve','Approve incident resolution','Approve and request citizen confirmation',
        <><p>{i.receipts.length} citizen records will move to awaiting confirmation.</p><TextField label="Resolution note"/></>,f=>({completion_note:str(f,'note')}))}>Approve & resolve incident</button>}
    </div>
    {(i.protected||i.disputed) && <div className="desk-notice desk-shield"><ShieldCheck size={22}/><div><strong>Privacy shield {data.members[0]?.anon_relay_token}</strong><p>{data.members.find(g=>g.dispute_reason)?.dispute_reason || 'Protected case · human review only'}</p></div></div>}
    <div className="desk-tabs" role="group" aria-label="Incident sections">{['Overview & evidence','Linked citizens','Work orders','AI & precedents','Audit timeline','Clarification'].map(t=><button key={t} aria-pressed={t===tab} onClick={()=>setTab(t)}>{t}</button>)}</div>
    {tab==='Overview & evidence' && <>
      {data.returned_work && <section className="desk-card" aria-label="Returned work">
        <h2>Returned by {deptName(data.returned_work.department_id)}</h2>
        <p>{data.returned_work.reason || 'No return reason was recorded.'}</p>
        {data.returned_work.orders.map(work=><div key={work.id}>
          {work.judge_verdict && <><h3>Judge flags</h3>
            <p>{work.judge_verdict.mismatch_reason || fmt(work.judge_verdict.verdict)}</p></>}
        </div>)}
        <h3>Department proof</h3>
        {data.returned_work.attachments.length
          ? <div className="desk-photos">{data.returned_work.attachments.map(image=><Photo key={image.id} image={image} token={token}/>)}</div>
          : <p className="desk-muted">The department returned this case without a photo.</p>}
      </section>}
      <Evidence data={data} token={token}/>
      {centralReview && !i.protected && !i.disputed && data.orders.length === 0 && i.receipts.length === 1 &&
        ['OPEN','IN_REVIEW'].includes(i.status) && <button onClick={()=>action('rerun-planner','Correct department and rerun Agent 1','Send to Agent 1',<>
          {deptField()}
          <TextField label="Reason for the department correction"/>
        </>,f=>({department_id:str(f,'department'),reason:str(f,'note')}))}>Correct department and rerun Agent 1</button>}
      {centralReview && <button onClick={()=>action('triage','Triage incident','Save correction',<>
        <label className="desk-field">Taluka<select name="taluka"><option value="">Keep current</option>{talukas.map(t=><option key={t.taluka_id} value={t.taluka_id}>{t.taluka_name}</option>)}</select></label>
        <label className="desk-field">Category<select name="category"><option value="">Keep current</option>{categories.map(c=><option key={c.category_id} value={c.category_id}>{c.label}</option>)}</select></label>
        <label className="desk-field">Priority<select name="priority"><option value="">Keep current</option>{['LOW','MEDIUM','HIGH','CRITICAL'].map(x=><option key={x}>{x}</option>)}</select></label>
      </>,f=>({taluka_id:str(f,'taluka')||null,category_id:str(f,'category')||null,priority:str(f,'priority')||null}),'PATCH')}>Assign taluka or correct triage</button>}
    </>}
    {tab==='Linked citizens' && <section className="desk-card"><h2>Individual receipts</h2>{i.receipts.map(g=><div className="desk-small-row" key={g.grievance_id}>
      <code>{g.grievance_id}</code><Badge state={g.status}/>{centralReview && i.receipts.length>1 && <button onClick={()=>action('split-grievance','Split grievance','Create separate incident',<TextField label="Why was this grouped incorrectly?"/>,f=>({grievance_id:g.grievance_id,reason:str(f,'note')}))}>Split into new incident</button>}</div>)}</section>}
    {!i.protected && <section className="desk-card">
      <h2>Incident grouping</h2>
      {data.members.filter(member => member.cluster_decision).map(member =>
        <div className="desk-small-row" key={member.grievance_id}>
          <strong>{member.grievance_id}</strong>
          <span>{fmt(member.cluster_decision)}{member.candidate_code ? ` · ${member.candidate_code}` : ''}</span>
          {member.best_active_cosine != null && member.threshold_used != null &&
            <span>Best active score {member.best_active_cosine.toFixed(3)} · Threshold {member.threshold_used.toFixed(2)}</span>}
        </div>)}
      {data.related_incidents?.map(item =>
        <div className="desk-small-row" key={item.incident_code}><strong>{item.incident_code}</strong><span>{fmt(item.status)} · {fmt(item.reason_code)}</span></div>)}
      <button onClick={()=>action('related-incidents','Link a related incident','Link incident',
        <><TextField name="incident" label="Related incident ID (INC-…)"/><TextField label="Why are these reports related?"/></>,
        f=>({incident_code:str(f,'incident'),reason:str(f,'note')}))}>Link related incident</button>
    </section>}
    {tab==='Work orders' && <section className="desk-card"><h2>Department coordination</h2>
      {!data.orders.length && <p className="desk-muted">No active work orders.</p>}
      {data.orders.map(w=><div className="desk-small-row" key={w.id}><strong>{deptName(w.department_id)}</strong><Badge state={w.status}/><span>{w.completion_note || w.waive_reason || w.instructions}</span>
        {w.dependencies?.map(dep=><span key={dep.department_id}>After {deptName(dep.department_id)} · {fmt(dep.status)}</span>)}
        {w.judge_verdict && <span>{w.judge_verdict.advisory_label} · {Math.round(w.judge_verdict.confidence*100)}% · {w.judge_verdict.mismatch_reason || w.judge_verdict.matched_items.join(', ')}</span>}
        {w.joint_work_order_id && i.status==='WAITING_ON_DEPT' && !['WORK_COMPLETED','WAIVED','VERIFIED_PASS'].includes(w.status) && <button onClick={()=>setDialog({title:'Waive department sub-task',submit:'Waive with reason',fields:<TextField label="Waiver reason"/>,action:f=>deskApi(token,`/work-orders/${w.id}/waive`,{reason:str(f,'note')})})}>Waive sub-task</button>}</div>)}
    </section>}
    {tab==='AI & precedents' && <>{data.verification_brief && <section className="desk-card">
      <h2>Verification checklist</h2><p>{data.verification_brief.expected_solution}</p>
      {Object.entries(data.verification_brief.department_checklists).map(([dept,items])=><div key={dept}>
        <strong>{deptName(dept)}</strong><ul>{items.map(item=><li key={item.id}>{item.requirement}</li>)}</ul>
      </div>)}</section>}<Precedents data={data}/></>}
    {tab==='Audit timeline' && <section className="desk-card"><h2>Audit timeline</h2><AuditTimeline entries={data.audit}/></section>}
    {tab==='Clarification' && <Thread data={data} token={token}/>}
    {dialog && <ActionDialog dialog={dialog} onClose={()=>setDialog(undefined)} onSuccess={()=>{setDialog(undefined);refresh();setNotice('Incident updated.')}}/>}
  </>
}

function JudgeRevisionInbox() {
  const paged = usePagedList('judge-revisions', async (token, offset) => {
    const data = await deskApi<{revisions: {work_order_id: string; incident_code: string}[]; total: number}>(
      token, pagePath('/department/judge-revisions', new URLSearchParams(), offset))
    return { rows: data.revisions, total: data.total, meta: undefined }
  }, item => item.work_order_id, true)
  if (!paged.rows.length) return null
  return <section className="desk-card desk-judge-inbox" aria-label="Judge notifications">
    <h2>Judge notifications</h2>
    <ul>{paged.rows.map(item => <li key={item.work_order_id}>
      <Link to={`/resolver/work-orders/${item.work_order_id}`}>{item.incident_code}</Link>
      <span>Changes requested · open the work order for the reason and what to resubmit</span>
    </li>)}</ul>
    <LoadMore shown={paged.rows.length} total={paged.total} loading={paged.loading} more={paged.more} error={paged.error}/>
  </section>
}

function ResolverQueue({ filter,title }: { filter:string;title:string }) {
  const [filters, setFilters] = useSearchParams()
  const query = new URLSearchParams(filters)
  query.set('filter', filter)
  const paged = usePagedList(`work-orders:${query}`, async (token, offset) => {
    const result = await deskApi<DeskPage & { orders: Order[]; assigned: number; in_progress: number; disputed: number }>(
      token, pagePath('/department/work-orders', query, offset))
    return { rows: result.orders, total: result.total, meta: result }
  }, row => row.id, true)
  const { rows, error, loading, refresh } = paged
  const { deptName }=useReference()
  return <><div className="desk-heading"><h1>{title}</h1><button onClick={refresh}><RefreshCw size={15} aria-hidden="true"/> Refresh</button></div>
    {filter === 'all' && <JudgeRevisionInbox />}
    {paged.meta && <QueueDeadline due={paged.meta.next_due} overdue={paged.meta.overdue} />}
    <QueueFilters filters={filters} apply={setFilters} defaultSort={filter === 'sla_at_risk' ? 'deadline' : 'newest'}
      lookup="#INC or #GRV" statuses={['ASSIGNED','IN_PROGRESS','PARTIALLY_RESOLVED','PENDING_VERIFICATION','VERIFIED_PASS','REVISION_REQUESTED','WORK_COMPLETED','WAIVED']} />
    {filter==='all' && <div className="desk-kpis">{[
      ['Assigned / new',paged.meta?.assigned],
      ['In progress',paged.meta?.in_progress],
      ['Reopened disputes',paged.meta?.disputed],
    ].map(([label,count])=><div className="desk-card" key={label}><span>{label}</span><strong>{count??'—'}</strong></div>)}</div>}
    {error && !rows.length && <ErrorState error={error}/>}
    {loading && !rows.length && !error&&<p role="status">Loading work orders…</p>}
    {!loading && !error && !rows.length&&<p className="desk-card">No work orders in this view.</p>}
    {!!rows.length && <section className="desk-queue" aria-label={title}>
      <div className="desk-queue-columns" aria-hidden="true"><span>Work order</span><span>Status</span><span>Deadline</span><span /></div>
      {rows.map(w=><article key={w.id} className="desk-queue-item">
        <div className="desk-queue-columns">
          <div className="desk-queue-identity"><strong className="desk-id">{w.incident_code}</strong>
            {!!w.grievance_ids?.length && <span className="desk-order-grievances">{w.grievance_ids.map(id => <code key={id}>{id}</code>)}</span>}
            <span>{deptName(w.department_id)} · {w.joint_work_order_id ? 'Joint work order' : 'Single department'}</span>
            {w.latest_submitted_at && <time dateTime={w.latest_submitted_at}>Filed {deadlineDate.format(Date.parse(w.latest_submitted_at))} IST</time>}
            {w.disputed && <span className="desk-urgent">Fresh proof required</span>}
            {w.sla_reminded_at && <span>Addressal sent a deadline reminder</span>}
          </div>
          <div><Badge state={w.status}/></div>
          <Countdown due={w.due_at} active={isActiveOrder(w.status)}/>
          <Link className="desk-button desk-queue-action" to={`/resolver/work-orders/${w.id}`}>Work on order <ArrowRight size={15}/></Link>
        </div>
        {w.dispute_reason && <details className="desk-queue-details"><summary>Dispute details</summary><p>{w.dispute_reason}</p></details>}
      </article>)}
    </section>}
    <LoadMore shown={rows.length} total={paged.total} loading={loading} more={paged.more} error={rows.length ? error : undefined}/>
  </>
}

function ResolverWorkspace() {
  const {id}=useParams()
  const navigate=useNavigate()
  const { deptName }=useReference()
  const path=`/work-orders/${id}`
  const {value:data,error,token,refresh}=useDeskData<Detail>(path, true)
  const [dialog,setDialog]=useState<Dialog>()
  const [notice,setNotice]=useState('')
  const [chat,setChat]=useState(false)
  const [uploading,setUploading]=useState(false)
  const [uploadError,setUploadError]=useState('')
  const [pendingSubmission, setPendingSubmission] = useState<{path:string; version:number}>()
  if(error)return <ErrorState error={error}/>
  if(!data)return <p role="status">Loading work order…</p>
  const savedOrder=data.orders[0]
  const awaitingRefresh = pendingSubmission?.path === path && (savedOrder.submission_version ?? 0) < pendingSubmission.version
  const w = awaitingRefresh ? {...savedOrder, status: 'PENDING_VERIFICATION' as const, judge_verdict: undefined} : savedOrder
  const i=data.incident
  const contacts = data.citizen_contacts ?? []
  const active=['ASSIGNED','IN_PROGRESS','PARTIALLY_RESOLVED','REVISION_REQUESTED'].includes(w.status)
  const blocked=w.dependencies?.some(dep=>!['VERIFIED_PASS','WORK_COMPLETED','WAIVED'].includes(dep.status))
  const started=['IN_PROGRESS','PARTIALLY_RESOLVED','REVISION_REQUESTED'].includes(w.status)
  const action=(name:string,title:string,submit:string,label:string,field:string,required=true)=>
    setDialog({title,submit,fields:<TextField label={label} required={required}/>,action:f=>deskApi(token,`${path}/${name}`,{[field]:str(f,'note')})})
  const checklist = w.checklist ?? []
  const matched = new Set(w.judge_verdict?.matched_items ?? [])
  function completeWork() {
    setDialog({
      title: 'Document completed work', submit: 'Submit for verification',
      fields: <TextField label="What work did you complete?"/>,
      action: async form => {
        const result = await deskApi<{status:string; submission_version?:number}>(token, `${path}/complete`, {completion_note:str(form,'note')})
        if (result.status === 'PENDING_VERIFICATION' && result.submission_version != null) {
          setPendingSubmission({path, version: result.submission_version})
        }
      },
    })
  }

  async function upload(e:FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form=e.currentTarget
    setUploading(true)
    setUploadError('')
    try {await deskApi(token,`${path}/atr-proof`,new FormData(form));form.reset();refresh();setNotice('After-repair proof uploaded.')}
    catch (err) {setUploadError(err instanceof Error?err.message:'Upload failed')}
    finally {setUploading(false)}
  }
  return <>
    <Link className="desk-back" to="/resolver/work-orders"><ArrowLeft size={16}/> Back to work orders</Link>
    <header className="desk-workspace-heading desk-row">
      <div><p className="desk-case-reference">{i.incident_code}</p><h1>{i.category || 'Department work order'}</h1><p>{deptName(w.department_id)}</p></div>
      <div className="desk-actions"><Badge state={w.status}/><Countdown due={w.due_at}/></div>
    </header>
    {w.status === 'PENDING_VERIFICATION' && <div className="desk-notice desk-judge-progress" role="status">
      <LoaderCircle size={20} aria-hidden="true"/>
      <div><strong>Completion Judge is reviewing your submission</strong><p>This page updates automatically. You can leave and come back to check the result.</p></div>
    </div>}
    {w.status === 'REVISION_REQUESTED' && <div className="desk-notice desk-rose" role="alert">
      <CircleAlert size={20} aria-hidden="true"/>
      <div><strong>The Completion Judge requested changes</strong>
        <p>{w.judge_verdict?.location_match === 'MISMATCH' ? 'The submitted photo did not match the reported location.'
          : w.judge_verdict?.mismatch_reason || 'The submission did not verify that the assigned work was completed.'}</p>
        <p>{w.proof_required
          ? w.proof_ready ? 'A fresh photo is ready. Update your completion note and resubmit.'
            : 'Upload a fresh after-repair photo taken at the reported site, then resubmit with a note describing the work completed.'
          : 'Update the completion note to address the Judge’s feedback, then resubmit. A photo is optional.'}</p>
      </div>
    </div>}
    {i.disputed&&<div className="desk-notice desk-rose"><div><strong>Reopened dispute · fresh after-repair proof required</strong><p>{data.members.find(g=>g.dispute_reason)?.dispute_reason || 'Review the redacted field instructions.'}</p></div></div>}
    {w.joint_work_order_id&&<div className="desk-notice"><Layers3 size={18}/> Joint work order · Complete your department’s part.</div>}
    {!w.is_redacted && i.receipts.length > 1 && <section className="desk-card desk-linked-grievances" aria-label="Grouped grievances">
      <header><Layers3 size={19} aria-hidden="true"/><div><h2>Grouped grievances</h2>
        <p>{i.receipts.length} grievances share this incident and your department’s work order.</p></div></header>
      <ul>{i.receipts.map(receipt => <li key={receipt.grievance_id}>
        <code>{receipt.grievance_id}</code>
        {receipt.submitted_at && <time dateTime={receipt.submitted_at}>Filed {deadlineDate.format(Date.parse(receipt.submitted_at))} IST</time>}
        <Badge state={receipt.status}/>
      </li>)}</ul>
    </section>}
    {notice&&<p role="status" className="desk-notice">{notice}</p>}
    <div className="desk-split">
      <div>
        {contacts.length > 0 && <section className="desk-card">
          <h2>Citizen contact</h2>
          {contacts.map(contact => <div className="desk-small-row" key={contact.grievance_id}>
            {contacts.length > 1 && <code>{contact.grievance_id}</code>}
            <CitizenContactDetails contact={contact}/>
          </div>)}
        </section>}
        <Evidence data={data} token={token} orderId={w.id}/>
        {data.precedents.length>0&&<Precedents data={data}/>}
      </div>
      <div className="desk-card desk-execution"><h2>Assigned work</h2><p>{w.instructions}</p>
        {!!checklist.length && <section className="desk-verification-checklist"><h3>What the Judge checks</h3>
          <ol>{checklist.map(item => <li key={item.id}><div>{item.requirement}</div>
            <span>{item.evidence_kind === 'VISUAL' && w.proof_required ? 'Photo evidence' : 'Written response'}</span>
            {w.judge_verdict && <span className={matched.has(item.id) ? 'desk-item-met' : 'desk-item-open'}>
              {matched.has(item.id) ? 'Supported' : 'Needs evidence'}
            </span>}
          </li>)}</ol>
          {w.status === 'REVISION_REQUESTED' && w.submitted_note &&
            <details><summary>Previous submission</summary><p className="desk-submitted-note">{w.submitted_note}</p></details>}
        </section>}
        <section><h3>Accept & start</h3>{blocked&&<p>Waiting for a prerequisite department.</p>}{w.status==='ASSIGNED' ? <button className="desk-primary" disabled={blocked} onClick={()=>action('accept','Accept work order','Accept & start','Field technician or crew (optional)','assigned_crew_note',false)}>Accept & start work</button>:<p className="desk-muted">{w.assigned_crew_note || fmt(w.status)}</p>}</section>
        <details className="desk-secondary-task"><summary>Interim relief</summary>{w.interim_relief_note&&<p>{w.interim_relief_note}</p>}<button disabled={!started} onClick={()=>action('interim-relief','Log temporary relief','Save interim relief','Work done so far','interim_relief_note')}>Log interim relief</button></details>
        <section><h3>After-repair proof & completion</h3>
          {w.sla_alerts?.map(alert => <p key={alert.tier}><Badge state={alert.tier}/> {fmt(alert.rule)}</p>)}
          {w.judge_verdict && <p>{w.judge_verdict.advisory_label} · {Math.round(w.judge_verdict.confidence * 100)}%</p>}
          {started && <p className="desk-muted">{w.proof_required
            ? (w.planner_photo_required ? 'The work checklist requires a fresh photo of the completed work.'
              : 'A fresh photo is required because the citizen provided a photo or disputed the earlier resolution.')
            : 'Photos are optional. Describe the work completed in your submission.'}</p>}
          {['VERIFIED_PASS','WORK_COMPLETED'].includes(w.status) && i.status === 'READY_FOR_CENTRAL_APPROVAL' && <p role="status">Ready for Addressal Officer approval.</p>}
          {uploadError&&<ErrorState error={uploadError}/>}
          {started&&w.proof_ready&&<p role="status">After-repair photo ready to submit.</p>}
          {started&&<details className="desk-secondary-task" open={w.proof_required && !w.proof_ready ? true : undefined}>
            <summary>{w.proof_required ? 'Upload required photo' : 'Add optional photo'}</summary>
            <form onSubmit={upload} className="desk-upload" aria-busy={uploading}><label className="desk-field">Choose an after-repair photo<input type="file" name="file" accept="image/png,image/jpeg,image/webp" required/></label><label className="desk-field">Caption <span className="desk-muted">(optional)</span><input name="caption" maxLength={300}/></label><button disabled={uploading}>{uploading?'Uploading…':'Upload photo'}</button></form>
          </details>}
          {w.completion_note&&<p>{w.completion_note}</p>}
          {started && <button className="desk-primary" disabled={uploading || (w.proof_required && !w.proof_ready)} onClick={completeWork}>Submit work completed</button>}</section>
        <div className="desk-actions"><button onClick={()=>setChat(!chat)}>Citizen clarification</button>{active&&<button onClick={()=>action('return','Return misrouted work','Return to Addressal Officer','Reason for return','reason')}>Return to Addressal Officer</button>}</div>
      </div>
    </div>
    {chat&&<Thread data={data} token={token} orderId={id}/>}
    {dialog&&<ActionDialog dialog={dialog} onClose={()=>setDialog(undefined)} onSuccess={()=>{if(dialog.title==='Return misrouted work'){navigate('/resolver/work-orders');return}setDialog(undefined);refresh();setNotice('Work order updated.')}}/>}
  </>
}
