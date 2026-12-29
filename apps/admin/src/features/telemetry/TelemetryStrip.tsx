import { ArrowUpRight, ChevronDown, Radio } from 'lucide-react'
import type { CaseContext, Recent } from './types'

export function TelemetryStrip({ recent, context, selected, following, onFollow, onSelect, status }: {
  recent?: Recent; context?: CaseContext; selected: string; following: boolean
  onFollow: (enabled: boolean) => void; onSelect: (id: string) => void; status: string
}) {
  const recentIds = [...new Set(recent?.cases.flatMap(item =>
    item.incident_id ? [item.id, item.incident_id] : [item.id]))]
  const statusById = new Map(recent?.cases.map(item => [item.id, item.status]))
  const displayStatus = (value: string) => value === 'WAITING_ON_DEPT' ? 'waiting on department' :
    value === 'RESOLVED_PENDING_ACK' ? 'awaiting citizen confirmation' : value.toLowerCase().replace(/_/g, ' ')
  if (selected && !recentIds.includes(selected)) recentIds.unshift(selected)
  return <header className="telemetry-page-header">
    <div className="telemetry-brand">
      <span className="telemetry-brand-icon"><img src="/nivaran-mark.png" width={32} height={32} alt="" /></span>
      <div><span>Nivaran AI</span><h1>Grievance activity</h1></div>
    </div>
    <div className="telemetry-controls">
      <div className="telemetry-case-picker">
        <select aria-label="Published cases" value={selected}
          onChange={event => { if (event.target.value) onSelect(event.target.value) }}>
          <option value="">Select a published case</option>
          {recentIds.map(id => {
            const status = statusById.get(id)
            const name = id.startsWith('ANON-') ? id : '#' + id
            return <option key={id} value={id}>{name}{status ? ' · ' + displayStatus(status) : ''}</option>
          })}
        </select>
        <ChevronDown size={15} aria-hidden="true" />
      </div>
      <label className="telemetry-switch" title="Automatically select the most recent published case">
        <input type="checkbox" role="switch" checked={following} onChange={event => onFollow(event.target.checked)} />
        <span>Follow Latest</span>
      </label>
      {context?.trace_url && <a href={context.trace_url} target="_blank" rel="noreferrer">Langfuse <ArrowUpRight size={15} /></a>}
      <span className={'telemetry-pill ' + (status === 'Live' ? 'positive' : '')} role="status"><Radio size={14} />{status}</span>
    </div>
  </header>
}
