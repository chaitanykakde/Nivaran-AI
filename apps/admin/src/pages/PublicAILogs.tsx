import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, ShieldCheck } from 'lucide-react'
import { API_BASE } from '../lib/config'
import './incident-desks.css'

type Case = {
  grievance_code: string; incident_code: string | null; status: string; routing_lane: string | null
  created_at: string | null; category_name: string | null; taluka_name: string | null; is_privacy_shielded: boolean; total_pipeline_ms: number | null
}
type Trace = { grievance: Case; stages: {name:string; [key:string]:unknown}[];
  official_notices?: {notice_id:string; revision:number; title:string; source_url:string | null}[];
  audit: {actor_type:string; action:string; stage:string; agent_explanation?:string[]; rationale?:string; proposed_action?:string; intake_decision?:string; intake_reply?:string; model?:string; confidence?:number; created_at:string}[];
  sla_alerts: {tier:string}[]; judge_decisions: {verdict:string|null;reason_code:string; confidence:number|null;verification_attempts:number;explanation:string}[]; planner_summary:string; work_orders:{department_id:string;status:string;proof_required:boolean;depends_on:string[]}[]; advisory:string }
const readable = (text:unknown) => typeof text === 'string' && text ? text.replace(/_/g,' ') : 'Not recorded'
function usePublic<T>(path:string) {
  const [result,setResult] = useState<{path:string; data?:T; error?:string}>()
  useEffect(()=>{
    const controller = new AbortController()
    if (!path) return
    fetch(API_BASE+'/api/public/ai-logs/'+path,{signal:controller.signal})
      .then(async response => {
        if (!response.ok) throw new Error(response.status===404?'Case not found.':'Transparency data is temporarily unavailable.')
        setResult({path,data:await response.json() as T})
      }).catch(error=>{if(!controller.signal.aborted)setResult({path,error:error.message})})
    return ()=>controller.abort()
  },[path])
  return result?.path===path?result:undefined
}

export default function PublicAILogs(){
  const {code}=useParams()
  const navigate=useNavigate()
  const recent=usePublic<{grievances:Case[]}>('recent?limit=10')
  const trace=usePublic<Trace>(code?encodeURIComponent(code):'')
  const row=trace?.data?.grievance
  return <main className="desk-main public-transparency">
    <Link className="desk-back" to="/"><ArrowLeft size={16}/> Officer sign-in</Link>
    <h1>Public AI Transparency</h1>
    <div className="desk-protected-columns">
      <aside className="desk-card">
        <form onSubmit={event=>{
          event.preventDefault()
          const query=String(new FormData(event.currentTarget).get('code')??'').trim().replace(/^#/,'')
          if(query)navigate('/public/ai-logs/'+encodeURIComponent(query))
        }}>
          <label className="desk-field">Case ID<input name="code" placeholder="GRV-…, INC-…, or ANON-…" required maxLength={65}/></label>
          <button className="desk-primary">Find trace</button>
        </form>
        <h2 className="mt-5">Published cases</h2>
        <p className="desk-muted">Newest first. Select a case to open its decision trace.</p>
        {recent?.error&&<p role="alert">{recent.error}</p>}
        {!recent&&<p role="status">Loading grievances…</p>}
        {recent?.data?.grievances.length===0&&<p>No demo cases are published.</p>}
        {recent?.data?.grievances.map(item=><Link aria-current={code===item.grievance_code?'page':undefined} className="desk-small-row" key={item.grievance_code} to={'/public/ai-logs/'+item.grievance_code}>
          {item.is_privacy_shielded&&<ShieldCheck size={16}/>}<strong>{item.grievance_code}</strong><span>{readable(item.status)}</span>{item.created_at&&<time className="desk-muted" dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time>}
        </Link>)}
      </aside>
      <section aria-label="Decision trace">
        {!code&&<p className="desk-card">Choose a grievance or search for a case to read its decision trace.</p>}
        {code&&!trace&&<p role="status">Loading trace…</p>}
        {trace?.error&&<p className="desk-card" role="alert">{trace.error}</p>}
        {row&&trace?.data&&<>
          <div className="desk-card"><h2>{row.grievance_code}{row.incident_code ? ` · ${row.incident_code}` : ''}</h2>
            <p>{readable(row.routing_lane??'Awaiting routing')} · {readable(row.status)}</p>
            <p>{row.total_pipeline_ms==null?'Resolution elapsed time unavailable':`Resolution elapsed time ${(row.total_pipeline_ms/1000).toFixed(1)} s`}</p>
          </div>
          {row.is_privacy_shielded&&<div className="desk-notice desk-shield"><ShieldCheck size={20}/> Privacy shielded · Human review required</div>}
          {!!trace.data.official_notices?.length && <article className="desk-card">
            <h2>Verified notice citations</h2>
            {trace.data.official_notices.map(notice => <p key={notice.notice_id}>
              {notice.source_url ? <a href={notice.source_url} target="_blank" rel="noopener noreferrer">{notice.title}</a>
                : <>{notice.title} · Department notice {notice.notice_id}</>} · Revision {notice.revision}
            </p>)}
          </article>}
          {trace.data.stages.map(stage=><article className="desk-card" key={stage.name}><h2>{stage.name}</h2>
            <dl>{Object.entries(stage).filter(([key,value])=>key!=='name'&&value!==null).map(([key,value])=><div className="desk-small-row" key={key}><dt>{readable(key)}</dt><dd>{typeof value==='boolean'?(value?'Yes':'No'):readable(String(value))}</dd></div>)}</dl>
          </article>)}
          <article className="desk-card"><h2>SLA watchdog</h2>{trace.data.sla_alerts.length?trace.data.sla_alerts.map(alert=><p key={alert.tier}>{readable(alert.tier)}</p>):<p>No recorded alerts.</p>}</article>
          <article className="desk-card"><h2>Planning and dispatch</h2><p>{trace.data.planner_summary}</p>
            <ul>{(trace.data.work_orders ?? []).map(work=><li className="desk-small-row" key={work.department_id}>
              <strong>{work.department_id}</strong><span>{readable(work.status)}</span>
              {work.proof_required&&<span>After-repair proof required</span>}
              {work.depends_on.length>0&&<span>Depends on {work.depends_on.join(', ')}</span>}
            </li>)}</ul>
          </article>
          {(trace.data.judge_decisions ?? []).length>0&&<article className="desk-card"><h2>Completion verification</h2>
            <ul>{(trace.data.judge_decisions ?? []).map((decision,index)=><li className="desk-small-row" key={index}>
              <strong>{readable(decision.verdict??decision.reason_code)}</strong>
              {decision.confidence!==null&&<span>{Math.round(decision.confidence*100)}% confidence</span>}
              <span>{decision.explanation}</span>
            </li>)}</ul>
          </article>}
          <article className="desk-card"><h2>Decision history</h2><p>{trace.data.advisory}</p>
            <ol className="desk-audit">{trace.data.audit.map((entry,index)=><li key={index}>
              <strong>{entry.stage}</strong><p>{readable(entry.action?.replace(/\./g,' '))}</p><time>{new Date(entry.created_at).toLocaleString()}</time>
              {entry.stage==='Intake' && (entry.action==='draft.started'||entry.action==='draft.clarified') &&
                <div><p>{entry.intake_decision==='AWAITING_CONFIRM'?'Decision · Ready for citizen confirmation':
                  entry.intake_decision==='NEEDS_INFO'?'Decision · Ask for more information':'Decision details unavailable for this recorded turn'}</p>
                  {entry.intake_reply&&<blockquote>{entry.intake_reply}</blockquote>}
                </div>}
              {(entry.agent_explanation?.length??0)>0&&<section><strong>Agent explanation</strong><ul>
                {entry.agent_explanation?.map(sentence=><li key={sentence}>{sentence}</li>)}
              </ul></section>}
              {entry.rationale&&<p>{entry.rationale}</p>}
              {entry.proposed_action&&<p>Planner proposal · {readable(entry.proposed_action)}</p>}
              <p>{readable(entry.actor_type)}{entry.model?` · ${entry.model}`:''}{typeof entry.confidence==='number'?` · ${Math.round(entry.confidence*100)}% confidence`:''}</p>
            </li>)}</ol>
          </article>
        </>}
      </section>
    </div>
  </main>
}
