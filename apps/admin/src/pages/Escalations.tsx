import { useEffect, useState } from 'react'
import { API_BASE } from '../lib/config'
import { useAuth } from '../lib/auth'

type Notification = { notification_id: string; grievance_id: string; department_id: string; level: string; kind: string; level_due_at: string; delivered_at: string }
type Timeline = { grievance_id: string; display_name: string; level: string; service_due_at: string; level_due_at: string; policy_version: string; intervention_required: boolean; history: Array<{ event_id: string; kind: string; to_level: string; occurred_at: string; level_due_at: string }> }
const date = (value: string) => new Date(value).toLocaleString()

export default function Escalations() {
  const { session } = useAuth()
  const central = session?.role !== 'OFFICER'
  const [notifications, setNotifications] = useState<Notification[]>([])
  const [deliveries, setDeliveries] = useState<Array<{ event_id: string; grievance_id: string; status: string; retry_count: number }>>([])
  const [id, setId] = useState('')
  const [timeline, setTimeline] = useState<Timeline | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function request(path: string) {
    const response = await fetch(`${API_BASE}/api/officer/escalations${path}`, { headers: { Authorization: `Bearer ${session?.token}` } })
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail || 'Unable to load escalation information')
    return body
  }
  async function refresh() {
    setBusy(true); setError('')
    try {
      setNotifications((await request('/notifications')).notifications)
      if (central) setDeliveries((await request('/delivery-status')).deliveries)
    } catch (e) { setError(e instanceof Error ? e.message : 'Request failed') }
    finally { setBusy(false) }
  }
  useEffect(() => { void refresh(); const timer = window.setInterval(() => { void refresh() }, 15000); return () => window.clearInterval(timer) }, [session?.token])
  return <main className="p-6 space-y-5">
    <h1 className="text-2xl font-semibold">Escalation ownership</h1>
    <p>Duty officer → supervisor → senior officer. The original service deadline stays visible alongside the current owner’s deadline.</p>
    <p>Demo owner labels identify responsibility. Access follows the existing department, taluka and protected-report permissions.</p>
    <button className="rounded border px-4 py-2" disabled={busy} onClick={() => void refresh()}>Refresh notifications</button>
    {error && <p role="alert">{error}</p>}
    <form className="flex gap-3" onSubmit={e => { e.preventDefault(); setBusy(true); setError(''); setTimeline(null); void request('/'+encodeURIComponent(id.trim())).then(setTimeline).catch(e => setError(e.message)).finally(() => setBusy(false)) }}>
      <label>Grievance ID <input required value={id} placeholder="GRV-2026-000001" onChange={e => setId(e.target.value)} className="border rounded p-2" /></label>
      <button className="rounded border px-4 py-2" disabled={busy}>Show ownership timeline</button>
    </form>
    {timeline && <section className="border rounded p-4 space-y-2">
      <h2 className="font-semibold">{timeline.grievance_id} · {timeline.level}</h2>
      <p>Owner: {timeline.display_name}</p><p>Policy: {timeline.policy_version}</p>
      <p>Service deadline: {date(timeline.service_due_at)}</p><p>Current level deadline: {date(timeline.level_due_at)}</p>
      {timeline.intervention_required && <p role="alert">Senior deadline missed. Human intervention is required; senior responsibility is retained.</p>}
      <ol>{timeline.history.map(event => <li key={event.event_id} className="border-t py-2">{date(event.occurred_at)} · {event.kind.replace(/_/g,' ')} · {event.to_level} · Due {date(event.level_due_at)}</li>)}</ol>
    </section>}
    <section><h2 className="font-semibold">Delivered in-app notifications</h2>
      {!notifications.length && <p>No notifications in your scope.</p>}
      <div className="overflow-auto"><table className="w-full text-left text-sm"><thead><tr>{['Report','Department','Owner level','Update','Level deadline','Delivered'].map(label => <th className="p-2" key={label}>{label}</th>)}</tr></thead>
        <tbody>{notifications.map(item => <tr className="border-t" key={item.notification_id}><td className="p-2"><button onClick={() => { setId(item.grievance_id); setError(''); setTimeline(null); void request('/'+item.grievance_id).then(setTimeline).catch(e => setError(e.message)) }}>{item.grievance_id}</button></td><td>{item.department_id}</td><td>{item.level}</td><td>{item.kind.replace(/_/g,' ')}</td><td>{date(item.level_due_at)}</td><td>{date(item.delivered_at)}</td></tr>)}</tbody></table></div>
    </section>
    {central && <section><h2 className="font-semibold">Notification delivery status</h2>
      <p>Delivered means saved in the scoped in-app inbox. Failed deliveries remain visible for investigation.</p>
      <ul>{deliveries.map(item => <li key={item.event_id}>{item.grievance_id} · {item.status} · Attempts retried: {item.retry_count}</li>)}</ul>
    </section>}
  </main>
}
