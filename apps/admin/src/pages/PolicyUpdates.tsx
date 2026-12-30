import { useEffect, useState } from 'react'
import { FileCheck2, UploadCloud, ShieldCheck } from 'lucide-react'
import { useAuth } from '../lib/auth'
import { API_BASE } from '../lib/config'

type State = { version: string | null; application_status?: string }
type Change = { category_id?: string; department_id?: string; taluka?: string; changes?: Record<string,{ before: unknown; after: unknown }> }
type Preview = { checksum: string; active_version: string | null; files: Record<string,{ added: Change[]; removed: Change[]; changed: Change[] }> }
type Report = { outcome?: string; errors?: Array<{file: string; row?: number; message: string}>; application?: {processed: number}; imports?: Array<{version: string; outcome: string; created_at: string}>; activations?: Array<{version: string; created_at: string}> }
const names: Record<string,string> = { 'department_directory.csv':'Departments','grievance_category_master.csv':'Complaint categories','local_rules.csv':'Local rules','fields.csv':'Questions' }
const labels: Record<string,string> = { responsible_department_id:'Responsible department',sla_days:'Days allowed',required_fields:'Required details',evidence_mode:'Completion evidence',escalation_hours:'Supervisor / senior time',sensitive:'Restricted access',identity_hiding:'Identity protection',auto_resolution_allowed:'Automatic completion allowed' }
const readable = (value: unknown): string => value == null ? 'Not set' : typeof value === 'boolean' ? value ? 'Yes' : 'No' : Array.isArray(value) ? value.join(', ') || 'None' : String(value)

export default function PolicyUpdates() {
  const { session, isReadOnly } = useAuth()
  const [active,setActive] = useState<State|null>(null)
  const [version,setVersion] = useState('V2')
  const [preview,setPreview] = useState<Preview|null>(null)
  const [report,setReport] = useState<Report|null>(null)
  const [error,setError] = useState('')
  const [busy,setBusy] = useState(false)
  async function request(path: string, init?: RequestInit) {
    const response=await fetch(`${API_BASE}/api/officer/policies${path}`,{...init,headers:{Authorization:`Bearer ${session?.token}`,...init?.headers}})
    const body=await response.json()
    if (!response.ok) { setReport(body); throw new Error(body.detail || 'Some files need correction. See the details below.') }
    return body
  }
  async function run(action:()=>Promise<void>) { setBusy(true);setError('');try { await action() } catch(e) {setError(e instanceof Error?e.message:'Please try again.')} finally {setBusy(false)} }
  useEffect(()=>{void run(async()=>{const state=await request('/active');setActive(state);setVersion(`V${state.version ? Number(state.version.slice(1)) + 1 : 2}`);setReport(await request('/history'))})},[session?.token])
  if (!active) return <section className="release-page"><header className="release-header"><h1>Policy updates</h1></header>
    {error ? <div role="alert" className="release-alert">{error}<button type="button" onClick={()=>void run(async()=>{setActive(await request('/active'));setReport(await request('/history'))})}>Retry</button></div> : <p role="status" className="console-loading">Loading current guidelines…</p>}
  </section>
  const nextNumber = active.version ? Number(active.version.slice(1)) + 1 : 2
  const nextVersion = `V${nextNumber}`
  const canInherit = nextNumber >= 5
  return <section className="release-page" aria-busy={busy}>
    <header className="release-header"><span className="release-kicker">Service guidelines</span><h1>Policy updates</h1></header>
    <div className="release-stats"><section><ShieldCheck size={22}/><div><small>In use now</small><strong>{active?.version??'V1 · Original guidelines'}</strong></div></section><section><FileCheck2 size={22}/><div><small>Open complaint updates</small><strong>{active?.application_status==='COMPLETE'?'Up to date':active?.version?'Waiting for updates':'Original guidelines'}</strong></div></section></div>
    {error&&<div role="alert" className="release-alert">{error}</div>}
    {isReadOnly&&<p className="release-note">You can review guidelines. An authorized officer must upload or activate changes.</p>}
    <section className="release-card"><div className="release-section-heading"><UploadCloud size={22}/><div>
      <h2>Prepare {nextVersion}</h2><p>{canInherit ? 'Upload changed files. Empty slots carry forward the current policy.' : 'Upload the four supplied CSV files for this version.'}</p>
    </div></div>
      <form className="release-form" onSubmit={e=>{
        e.preventDefault()
        const slots=new FormData(e.currentTarget)
        const data=new FormData()
        data.set('expected_active', active.version ?? '')
        for (const name of Object.keys(names)) {
          const file=slots.get(name)
          if (file instanceof File && file.size) data.append('files',file)
        }
        if (!data.has('files')) {setError('Choose at least one configuration CSV.');return}
        setPreview(null)
        void run(async()=>{
          const staged=await request('/prepare',{method:'POST',body:data})
          setVersion(staged.version)
          setReport(staged)
          setPreview(await request(`/${staged.version}/preview`))
        })
      }}>
        {Object.entries(names).map(([file,label])=>
          <label key={file} className="release-upload">{label}<input name={file} type="file" accept=".csv" required={!canInherit} disabled={busy||isReadOnly}/><span>{file}</span></label>
        )}
        <div className="release-actions"><button className="release-primary" disabled={busy||isReadOnly}>{busy?'Checking…':'Validate and preview'}</button>
          <button type="button" disabled={busy} onClick={()=>void run(async()=>{setVersion(nextVersion);setPreview(await request(`/${nextVersion}/preview`))})}>Review a prepared version</button>
        </div>
      </form>
    </section>
    {preview&&<section className="release-card"><h2>2. Review the changes</h2><p>From {preview.active_version??'V1'} to {version}. Nothing changes until you select Apply.</p>
      {Object.entries(preview.files).map(([file,diff])=><details className="release-details" key={file} open={diff.changed.length>0}><summary>{names[file]||file}<span>{diff.added.length} added · {diff.changed.length} changed · {diff.removed.length} removed</span></summary>
        <div className="release-table-wrap"><table className="release-table"><thead><tr><th>Item</th><th>What changes</th><th>Current</th><th>New</th></tr></thead><tbody>{diff.changed.flatMap((row,index)=>Object.entries(row.changes||{}).map(([field,value])=><tr key={`${index}:${field}`}><td>{row.category_id||row.department_id||row.taluka||'Question'}</td><td>{labels[field]||field.replace(/_/g,' ')}</td><td>{readable(value.before)}</td><td>{readable(value.after)}</td></tr>))}{!diff.changed.length&&<tr><td colSpan={4}>No existing items change.</td></tr>}</tbody></table></div>
      </details>)}
      <div className="release-apply"><p>Open cases will use these guidelines. Work already in progress may need an officer’s review.</p><button className="release-primary" disabled={busy||isReadOnly||version!==nextVersion} onClick={()=>void run(async()=>{const outcome=await request(`/${version}/activate`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({checksum:preview.checksum,expected_active_version:preview.active_version})});setActive(await request('/active'));setReport(outcome);setPreview(null)})}>Apply {version} guidelines</button></div>
    </section>}
    <section className="release-card"><h2>Recent activity</h2>{report?.outcome&&<p className="release-success">{report.outcome==='VALIDATED'?'The files passed all checks. Review the changes before applying.':report.outcome==='REJECTED'?'The files were not accepted. Correct the issues below.':'Please review the result.'}</p>}{report?.application&&<p className="release-success">Guidelines applied. {report.application.processed} open complaints updated.</p>}
      {!!report?.errors?.length&&<ul className="release-issues">{report.errors.map((item,index)=><li key={index}><strong>{names[item.file]||item.file}{item.row?` · Row ${item.row}`:''}</strong><p>{item.message}</p></li>)}</ul>}
      {report?.imports?.map((item,index)=><p className="release-history-row" key={index}><strong>{item.version}</strong><span>{item.outcome==='VALIDATED'?'Files checked':item.outcome==='REJECTED'?'Corrections needed':'Version already uploaded'}</span><time>{new Date(item.created_at).toLocaleString()}</time></p>)}
      {!report?.imports?.length&&!report?.outcome&&!report?.application&&<p className="release-empty">No uploads to show yet.</p>}
    </section>
  </section>
}
