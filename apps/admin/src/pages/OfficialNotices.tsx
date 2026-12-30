import { FormEvent, useEffect, useState } from 'react'
import { API_BASE } from '../lib/config'
import { useAuth } from '../lib/auth'

type Notice = {
  notice_id: string; run_id: string; title: string; status: string; source_url?: string
  notice_type?: string; summary_en?: string; citizen_next_steps: string[]
  department_ids: string[]; category_ids: string[]; taluka_scope: string[]
  effective_from?: string; valid_until?: string; match_terms?: string[]; auto_resolve_eligible?: boolean
}
type Run = { run_id: string; trigger: string; status: string; has_upload?: boolean; summary?: {
  counts?: Record<string, number>; sources?: {source_id: string; status: string; error?: string}[]
} }
type Workspace = { notices: Notice[]; runs: Run[]; sources: {source_id:string;issuer:string}[] }
const label = (value: string) => value.toLowerCase().replace(/_/g, ' ')
const split = (value: FormDataEntryValue | null) => String(value ?? '').split(',').map(part => part.trim()).filter(Boolean)
const dateInIndia = (value: string) => new Intl.DateTimeFormat('en-CA', {timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date(value))
const types = ['OUTAGE_NOTICE', 'SCHEDULE_ROUTINE', 'POLICY_CHANGE', 'FRAUD_ALERT']

export default function OfficialNotices({ departmentDesk = false }: { departmentDesk?: boolean }) {
  const { session } = useAuth()
  const token = session?.token
  const [data,setData] = useState<Workspace>()
  const [revision,setRevision] = useState(0)
  const [notice,setNotice] = useState<Notice>()
  const [feedback,setFeedback] = useState('')
  const [error,setError] = useState('')
  const [working,setWorking] = useState(false)
  const [feed,setFeed] = useState('')
  const [unavailable,setUnavailable] = useState(false)
  const queued = data?.runs.some(run => ['QUEUED','RUNNING'].includes(run.status))

  useEffect(() => {
    const controller = new AbortController()
    if (!token) return
    fetch(API_BASE + '/api/officer/official-notices', {
      headers:{Authorization:'Bearer '+token}, signal:controller.signal,
    }).then(async response => {
      const body = await response.json()
      if (response.status===404 && body.detail==='Official notices are disabled') {
        setUnavailable(true)
        setError('')
        return
      }
      if (!response.ok) throw new Error(body.detail || 'Could not load official notices.')
      setUnavailable(false)
      setData(body)
    }).catch(err => { if (!controller.signal.aborted) setError(err.message) })
    return () => controller.abort()
  }, [token,revision])

  useEffect(() => {
    if (!queued) return
    const timer = window.setInterval(() => setRevision(value => value+1),3000)
    return () => window.clearInterval(timer)
  }, [queued])

  async function action(path: string, body?: FormData | object) {
    if (!token) return
    setWorking(true); setError(''); setFeedback('')
    try {
      const headers = new Headers({Authorization:'Bearer '+token})
      if (body && !(body instanceof FormData)) headers.set('Content-Type','application/json')
      const response = await fetch(API_BASE+'/api/officer/official-notices'+path, {
        method:'POST',headers,body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
      })
      const result = await response.json()
      if (!response.ok) throw new Error(typeof result.detail==='string' ? result.detail : 'Check the notice fields.')
      setFeedback(result.run_id ? `Run ${result.run_id} · ${label(result.status)}` : `Notice ${label(result.status)}.`)
      setNotice(undefined)
      setRevision(value=>value+1)
    } catch(err) {
      setError(err instanceof Error ? err.message : 'Notice action failed.')
    } finally { setWorking(false) }
  }

  function review(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!notice) return
    const data = new FormData(event.currentTarget)
    const decision = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') || 'APPROVE'
    const summary = decision === 'APPROVE' ? {
      is_citizen_relevant:true, confidence:1, title:data.get('title'), notice_type:data.get('type'),
      summary_en:data.get('summary'), citizen_next_steps:String(data.get('steps') || '').split('\n').map(item=>item.trim()).filter(Boolean),
      department_ids:split(data.get('departments')), category_ids:split(data.get('categories')),taluka_scope:split(data.get('talukas')),
      effective_from:data.get('from'), valid_until:data.get('until'),
    } : undefined
    void action('/'+notice.notice_id+'/review',{decision,reason:data.get('reason'),summary})
  }

  function submitNotice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    if (!session?.department_id) return
    const request = {
      source_url:data.get('source'),
      match_terms:split(data.get('terms')),
      summary:{
        is_citizen_relevant:true, confidence:1, title:data.get('title'), notice_type:data.get('type'),
        department_ids:[session.department_id], category_ids:split(data.get('categories')),
        taluka_scope:split(data.get('talukas')), summary_en:data.get('summary'),
        citizen_next_steps:String(data.get('steps') || '').split('\n').map(line=>line.trim()).filter(Boolean),
        effective_from:data.get('from'),valid_until:data.get('until'),
      },
    }
    const file = data.get('file')
    if (file instanceof File && file.size) {
      const upload = new FormData()
      upload.set('notice', JSON.stringify(request))
      upload.set('file', file)
      void action('/department/upload', upload)
    } else {
      void action('/department', request)
    }
  }

  async function download(runId: string) {
    try {
      const response = await fetch(API_BASE+'/api/officer/official-notices/runs/'+runId+'/upload',{
        headers:{Authorization:'Bearer '+token},
      })
      if (!response.ok) throw new Error('Circular download unavailable.')
      const href=URL.createObjectURL(await response.blob())
      const link=document.createElement('a'); link.href=href; link.download='circular'; link.click()
      window.setTimeout(()=>URL.revokeObjectURL(href),1000)
    } catch(err) { setError(err instanceof Error ? err.message : 'Circular download failed.') }
  }

  return <>
    <header className="desk-workspace-heading"><h1>Official notices</h1></header>
    {error && <p className="desk-notice" role="alert">{error}</p>}
    {feedback && <p className="desk-notice" role="status">{feedback}</p>}
    {unavailable ? <section className="desk-card"><h2>Notices are not enabled</h2><p>This deployment is not accepting notice uploads.</p><button onClick={()=>setRevision(value=>value+1)}>Check again</button></section> : <>
    {!data&&!error&&<p role="status" className="console-loading">Loading notices…</p>}
    <div className="desk-split desk-notice-layout">
      {departmentDesk ? <section className="desk-card">
        <h2>Publish a department notice</h2>
        <form className="desk-dialog" onSubmit={submitNotice}>
          <label className="desk-field">Title<input name="title" required maxLength={300}/></label>
          <label className="desk-field">Official notice link<input name="source" type="url" required/></label>
          <label className="desk-field">Circular (optional)<input name="file" type="file" accept=".pdf,.txt"/></label>
          <label className="desk-field">Type<select name="type">
            {types.map(type=><option key={type} value={type}>{label(type)}</option>)}
          </select></label>
          <label className="desk-field">Summary<textarea name="summary" required maxLength={1200}/></label>
          <label className="desk-field">Citizen next steps, one per line<textarea name="steps" required/></label>
          <label className="desk-field">Category IDs, separated by commas<input name="categories" required/></label>
          <label className="desk-field">Taluka IDs or ALL<input name="talukas" defaultValue={session?.taluka_scope ?? undefined} readOnly={!!session?.taluka_scope} required/></label>
          <label className="desk-field">Matching phrases, separated by commas<input name="terms" placeholder="water rationing schedule, पाणी वाटप वेळापत्रक" required/></label>
          <label className="desk-field">Effective date<input name="from" type="date" required/></label>
          <label className="desk-field">Last valid date<input name="until" type="date" required/></label>
          <button className="desk-primary" disabled={working}>Publish notice</button>
        </form>
      </section> : <section className="desk-card">
        <h2>Collector</h2>
        <div className="desk-actions">
          <label className="desk-field">Official feed<select value={feed} onChange={event=>setFeed(event.target.value)}>
            <option value="">Select a department feed</option>
            {data?.sources?.map(source=><option key={source.source_id} value={source.source_id}>{source.issuer}</option>)}
          </select></label>
          <button className="desk-primary" disabled={working || !feed} onClick={()=>void action('/sync',{source_id:feed})}>Sync selected feed</button>
          <button disabled={working} onClick={()=>setRevision(value=>value+1)}>Refresh</button>
        </div>
        <form className="desk-dialog" onSubmit={event=>{event.preventDefault();void action('/uploads',new FormData(event.currentTarget))}}>
          <h3>Upload a circular</h3>
          <label className="desk-field">Title<input name="title" required maxLength={300}/></label>
          <label className="desk-field">PDF or text<input name="file" type="file" accept=".pdf,.txt" required/></label>
          <button disabled={working}>Queue circular</button>
        </form>
        <h3>Recent runs</h3>
        {data?.runs.map(run=><details key={run.run_id} className="desk-secondary-task">
          <summary>{label(run.trigger)} · {label(run.status)}</summary>
          <p><code>{run.run_id}</code></p>
          {Object.entries(run.summary?.counts || {}).map(([name,count])=><p key={name}>{label(name)} · {count}</p>)}
          {run.summary?.sources?.map(source=><p key={source.source_id}>{source.source_id} · {label(source.status)}</p>)}
        </details>)}
      </section>}
      <section className="desk-card">
        <h2>Notices</h2>
        {data?.notices.length===0 && <p>No notices collected.</p>}
        {data?.notices.map(item=><article className="desk-small-row" key={item.notice_id}>
          <div><strong>{item.title}</strong><p>{label(item.status)}{item.auto_resolve_eligible ? ' · Informational resolution approved' : ''}</p></div>
          {!departmentDesk && ['PENDING_REVIEW','NEEDS_MANUAL_SUMMARY','ACTIVE','SCHEDULED'].includes(item.status) &&
            <button disabled={working} onClick={()=>setNotice(item)}>{['ACTIVE','SCHEDULED'].includes(item.status)?'Manage':'Review'}</button>}
        </article>)}
        {notice && <form key={notice.notice_id} className="desk-dialog" onSubmit={review}>
          <h3>{notice.title}</h3>
          {notice.source_url && <a href={notice.source_url} target="_blank" rel="noopener noreferrer">Open source</a>}
          {data?.runs.some(run=>run.run_id===notice.run_id && run.has_upload) &&
            <button type="button" onClick={()=>void download(notice.run_id)}>Download circular</button>}
          {!['ACTIVE','SCHEDULED'].includes(notice.status) && <>
            <label className="desk-field">Title<input name="title" defaultValue={notice.title} required maxLength={300}/></label>
            <div className="desk-field">
              <label htmlFor="official-notice-type">Type</label>
              <select id="official-notice-type" name="type" defaultValue={notice.notice_type}>
                {types.map(type=><option key={type} value={type}>{label(type)}</option>)}
              </select>
            </div>
            <label className="desk-field">Summary<textarea name="summary" required maxLength={1200} defaultValue={notice.summary_en}/></label>
            <label className="desk-field">Next steps, one per line<textarea name="steps" defaultValue={notice.citizen_next_steps.join('\n')}/></label>
            <label className="desk-field">Department IDs<input name="departments" required defaultValue={notice.department_ids.join(', ')}/></label>
            <label className="desk-field">Category IDs<input name="categories" required defaultValue={notice.category_ids.join(', ')}/></label>
            <label className="desk-field">Taluka IDs or ALL<input name="talukas" required defaultValue={notice.taluka_scope.join(', ')}/></label>
            {!!notice.match_terms?.length && <>
              <p>Matching phrases · {notice.match_terms.join(', ')}</p>
            </>}
            <label className="desk-field">Effective date<input name="from" type="date" required defaultValue={notice.effective_from ? dateInIndia(notice.effective_from) : undefined}/></label>
            <label className="desk-field">Last valid date<input name="until" type="date" required defaultValue={notice.valid_until ? dateInIndia(new Date(Date.parse(notice.valid_until)-1000).toISOString()) : undefined}/></label>
          </>}
          <label className="desk-field">Decision reason<textarea name="reason" required maxLength={300}/></label>
          <div className="desk-actions">
            {['ACTIVE','SCHEDULED'].includes(notice.status)
              ? <button disabled={working} value="REVOKE">Revoke</button>
              : <><button disabled={working} value="APPROVE" className="desk-primary">Approve notice</button>
                  <button disabled={working} value="REJECT" formNoValidate>Reject notice</button></>}
            <button type="button" onClick={()=>setNotice(undefined)}>Cancel</button>
          </div>
        </form>}
      </section>
    </div>
    </>}
  </>
}
