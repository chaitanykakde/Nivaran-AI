import { ArrowUpRight, Radio } from 'lucide-react'
import { ArchitectureViewer } from './ArchitectureViewer'
import type { CaseContext } from './types'

export function TelemetryStrip({ context, following, onFollow, status }: {
  context?: CaseContext; following: boolean
  onFollow: (enabled: boolean) => void; status: string
}) {
  return <header className="telemetry-page-header">
    <div className="telemetry-brand">
      <span className="telemetry-brand-icon"><img src="/nivaran-mark.png" width={32} height={32} alt="" /></span>
      <div><span>Nivaran AI</span><h1>Grievance activity</h1></div>
    </div>
    <div className="telemetry-controls">
      <label className="telemetry-switch" title="Automatically select the most recent published case">
        <input type="checkbox" role="switch" checked={following} onChange={event => onFollow(event.target.checked)} />
        <span>Follow Latest</span>
      </label>
      {context?.trace_url && <a href={context.trace_url} target="_blank" rel="noreferrer">Langfuse <ArrowUpRight size={15} /></a>}
      <span className={'telemetry-pill ' + (status === 'Live' ? 'positive' : '')} role="status"><Radio size={14} />{status}</span>
      <ArchitectureViewer />
    </div>
  </header>
}
