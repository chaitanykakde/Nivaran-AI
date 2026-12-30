import { departmentRoleLabel } from '../lib/officerLabels'
import { useEffect, useState } from 'react'
import { Bell, Clock3, UserCheck, AlertCircle } from 'lucide-react'
import LoadMore from '../components/LoadMore'
import { LIST_PAGE_SIZE, usePagedList } from '../lib/usePagedList'
import { API_BASE } from '../lib/config'
import { useAuth } from '../lib/auth'

type Notice = { notification_id:string;grievance_id:string;department_id:string;level:string;kind:string;level_due_at:string;delivered_at:string }
type Delivery = {event_id:string;grievance_id?:string;incident_code?:string;status:string;retry_count:number}
type SlaReminder = {event_id:string;incident_code:string;tier:string;due_at:string;recorded_at:string;audience_key:string}
type Timeline = {grievance_id:string;display_name:string;level:string;service_due_at:string;level_due_at:string;policy_version:string;intervention_required:boolean;history:Array<{event_id:string;kind:string;to_level:string;occurred_at:string;level_due_at:string}>}
const date=(value:string)=>new Date(value).toLocaleString()
const owner=departmentRoleLabel
const update=(kind:string)=>({DUTY_ASSIGNED:'An officer has been assigned',ADVANCED:'Responsibility moved to the next officer',INTERVENTION_REQUIRED:'Addressal Officer intervention required',POLICY_UPDATED:'Guidelines and deadlines updated',RECONCILED:'Earlier deadline recorded'}[kind]||'Complaint updated')

export default function Escalations() {
  const {session}=useAuth()
  const central=session?.role!=='OFFICER'
  const [deliveries,setDeliveries]=useState<Delivery[]>([])
  const [id,setId]=useState('')
  const [timeline,setTimeline]=useState<Timeline|null>(null)
  const [forwardReason,setForwardReason]=useState('')
  const [showForward,setShowForward]=useState(false)
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  const [loaded,setLoaded]=useState(false)
  async function request(path:string) {
    const response=await fetch(`${API_BASE}/api/officer/escalations${path}`,{headers:{Authorization:`Bearer ${session?.token}`}})
    const body=await response.json();if(!response.ok)throw new Error(body.detail||'We could not load these updates. Please try again.');return body
  }
  const inbox = usePagedList('escalation-notifications', async (_, offset) => {
    const data = await request(`/notifications?limit=${LIST_PAGE_SIZE}&offset=${offset}`) as { notifications: Notice[]; total: number }
    return { rows: data.notifications, total: data.total, meta: undefined }
  }, item => item.notification_id, true)
  const reminders = usePagedList('sla-notifications', async (_, offset) => {
    const data = await request(`/sla-notifications?limit=${LIST_PAGE_SIZE}&offset=${offset}`) as { reminders: SlaReminder[]; total: number }
    return { rows: data.reminders, total: data.total, meta: undefined }
  }, item => item.event_id, true)
  const notices = inbox.rows
  const slaReminders = reminders.rows
  async function loadDelivery() {
    if (!central) return
    try {
      const [escalation,slaDelivery] = await Promise.all([request('/delivery-status?pending_only=true'),request('/sla-delivery-status?pending_only=true')])
      setDeliveries([...escalation.deliveries,...slaDelivery.deliveries])
      setLoaded(true)
    } catch (e) { setError(e instanceof Error ? e.message : 'Please try again.') }
  }
  async function refresh() {
    inbox.refresh()
    reminders.refresh()
    await loadDelivery()
  }
  async function lookup(value:string){setBusy(true);setError('');setTimeline(null);setShowForward(false);setForwardReason('');try{setTimeline(await request('/'+encodeURIComponent(value.trim())))}catch(e){setError(e instanceof Error?e.message:'Please try again.')}finally{setBusy(false)}}
  async function forward(e?: React.FormEvent){
    e?.preventDefault()
    if(!timeline)return
    const reason=forwardReason.trim()
    if(reason.length<10){setError('Please enter at least 10 characters explaining why this complaint needs the next officer.');return}
    setBusy(true);setError('')
    try{
      const response=await fetch(`${API_BASE}/api/officer/escalations/${encodeURIComponent(timeline.grievance_id)}/forward`,{method:'POST',headers:{Authorization:`Bearer ${session?.token}`,'Content-Type':'application/json'},body:JSON.stringify({request_id:crypto.randomUUID(),from_level:timeline.level,reason})})
      const body=await response.json();if(!response.ok)throw new Error(body.detail||'Could not forward this complaint.')
      setShowForward(false);setForwardReason('')
      await lookup(timeline.grievance_id);await refresh()
    }catch(e){setError(e instanceof Error?e.message:'Please try again.')}finally{setBusy(false)}
  }
  useEffect(()=>{void loadDelivery();const timer=window.setInterval(()=>{ if (!document.hidden) void loadDelivery() },15000);return()=>window.clearInterval(timer)},[session?.token])
  return <section className="release-page" aria-busy={busy}>
    <header className="release-header"><span className="release-kicker">Complaint follow-up</span><h1>Responsibility and deadlines</h1></header>
    <div className="release-stats"><section><Bell size={22}/><div><small>Updates delivered</small><strong>{inbox.total ?? '—'}</strong></div></section>{central&&<section><AlertCircle size={22}/><div><small>Delivery needs attention</small><strong>{deliveries.filter(item=>item.status==='FAILED').length}</strong></div></section>}</div>
    <details className="console-help"><summary>Officer hierarchy</summary><p>Duty Officer → Supervisor → Senior Officer → Addressal Officer</p></details>
    {error&&<div className="release-alert" role="alert">{error}</div>}
    <section className="release-card"><h2>Find a complaint</h2><form className="release-form" onSubmit={e=>{e.preventDefault();void lookup(id)}}><label>Complaint number<input required value={id} placeholder="GRV-2026-000001" onChange={e=>setId(e.target.value)}/></label><div className="release-actions"><button className="release-primary" disabled={busy}>View follow-up history</button><button type="button" disabled={busy} onClick={()=>void refresh()}>Refresh updates</button></div></form></section>
    {timeline&&<section className="release-card"><div className="release-section-heading"><UserCheck size={22}/><div><h2>{timeline.grievance_id}</h2><p>{timeline.intervention_required?'Addressal Officer':owner(timeline.level)} is responsible now.</p></div></div><p><strong>{timeline.display_name.replace('Demo ','Sample ')}</strong></p><p className="release-note">Department accounts share the same work tools. The current responsibility determines who receives follow-up alerts.</p><div className="release-stats"><section><Clock3 size={22}/><div><small>Service deadline</small><strong>{date(timeline.service_due_at)}</strong></div></section><section><Clock3 size={22}/><div><small>Current officer’s deadline</small><strong>{date(timeline.level_due_at)}</strong></div></section></div>
      {timeline.intervention_required&&<div className="release-alert" role="status">The Senior Officer’s deadline has passed. Addressal Officer intervention is required; the department continues the assigned work.</div>}
      <h2>Follow-up history</h2>
      {!central&&!timeline.intervention_required&&timeline.level===(session?.department_level||'DUTY')&&(
        !showForward
          ? <button type="button" className="release-primary" disabled={busy} onClick={()=>setShowForward(true)}>{timeline.level==='SENIOR'?'Request Addressal Officer intervention':'Escalate / Forward to '+(timeline.level==='DUTY'?'Supervisor':'Senior Officer')}</button>
          : <form className="release-form" onSubmit={e=>void forward(e)}>
              <label>Reason for escalation (min 10 characters)
                <input required minLength={10} maxLength={1000} value={forwardReason} onChange={e=>setForwardReason(e.target.value)} placeholder="Explain why this complaint needs the next level..."/>
              </label>
              <div className="release-actions">
                <button type="submit" className="release-primary" disabled={busy}>{timeline.level==='SENIOR'?'Request intervention':'Confirm escalation'}</button>
                <button type="button" disabled={busy} onClick={()=>{setShowForward(false);setForwardReason('')}}>Cancel</button>
              </div>
            </form>
      )}
      <ol className="release-timeline">{timeline.history.map(event=><li key={event.event_id}><time>{date(event.occurred_at)}</time><strong>{update(event.kind)}</strong><p>{owner(event.to_level)} · Response due {date(event.level_due_at)}</p></li>)}</ol>
    </section>}
    <section className="release-card"><h2>Complaint inbox updates</h2>{inbox.error&&!notices.length?<p role="alert">{inbox.error}</p>:inbox.loading&&!notices.length?<p role="status">Loading inbox…</p>:!notices.length?<p className="release-empty">You have no updates to review.</p>:<div className="release-table-wrap"><table className="release-table"><thead><tr><th>Complaint</th><th>Responsible position</th><th>Update</th><th>Response due</th></tr></thead><tbody>{notices.map(item=><tr key={item.notification_id}><td><button onClick={()=>{setId(item.grievance_id);void lookup(item.grievance_id)}}>{item.grievance_id}</button></td><td>{owner(item.level)}</td><td>{update(item.kind)}</td><td>{date(item.level_due_at)}</td></tr>)}</tbody></table></div>}<LoadMore shown={notices.length} total={inbox.total} loading={inbox.loading} more={inbox.more} error={notices.length ? inbox.error : undefined}/></section>
    <section className="release-card"><h2>Work deadline reminders</h2><p className="release-note">Inbox delivery; email and text delivery are separate.</p>{reminders.error&&!slaReminders.length?<p role="alert">{reminders.error}</p>:reminders.loading&&!slaReminders.length?<p role="status">Loading reminders…</p>:!slaReminders.length?<p className="release-empty">No active work reminders to review.</p>:<div className="release-table-wrap"><table className="release-table"><thead><tr><th>Incident</th><th>Reminder</th><th>Work due</th><th>Reached inbox</th></tr></thead><tbody>{slaReminders.map(item=><tr key={item.event_id}><td>{item.incident_code}</td><td>{{WATCH:'Check progress',HIGH_RISK:'Deadline approaching',CRITICAL:'Action needed now',BREACHED:'Work is overdue'}[item.tier]||'Review work progress'}</td><td>{date(item.due_at)}</td><td>{date(item.recorded_at)}</td></tr>)}</tbody></table></div>}<LoadMore shown={slaReminders.length} total={reminders.total} loading={reminders.loading} more={reminders.more} error={slaReminders.length ? reminders.error : undefined}/></section>
    {central&&<section className="release-card"><h2>Delivery status</h2>{!loaded||error?<p className="release-empty">{error?'Delivery status is unavailable.':'Loading delivery status…'}</p>:!deliveries.some(item=>item.status!=='SENT')?<p className="release-success">All queued updates have reached their inboxes.</p>:deliveries.filter(item=>item.status!=='SENT').map(item=><p className="release-history-row" key={item.event_id}><strong>{item.grievance_id||item.incident_code}</strong><span>{item.status==='FAILED'?'Needs attention':'Will try again shortly'}</span></p>)}</section>}
  </section>
}
