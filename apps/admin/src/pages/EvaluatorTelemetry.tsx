import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Play, Pause, Search, X } from 'lucide-react'
import type { Stage } from '../features/telemetry/types'
import { OperationsFeed } from '../features/telemetry/OperationsFeed'
import { TelemetryStrip } from '../features/telemetry/TelemetryStrip'
import { WorkflowGraph } from '../features/telemetry/WorkflowGraph'
import { workflow } from '../features/telemetry/store'
import { stageDetails } from '../features/telemetry/stageDetails'
import { useRecentCases, useTelemetryStream } from '../features/telemetry/useTelemetryStream'
import '../features/telemetry/telemetry.css'

const path = '/public/telemetry'

export default function EvaluatorTelemetry() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const [query, setQuery] = useState(id)
  const [searchError, setSearchError] = useState('')
  useEffect(() => { setQuery(id); setSearchError('') }, [id])
  const [following, setFollowing] = useState(!id)
  const { recent, error: recentError } = useRecentCases(following)
  const newest = recent?.cases[0]?.id
  const selected = (following ? newest ?? id : id).replace(/^#/, '').toUpperCase()
  const { entry, status, error, retry } = useTelemetryStream(selected)
  useEffect(() => { if (following && selected) setQuery(selected) }, [following, selected])
  const [filter, setFilter] = useState<{ id: string; stage: Stage | '' }>()
  const filterStage = filter?.id === selected ? filter.stage : ''
  const filterByStage = (stage: Stage | '') => setFilter({ id: selected, stage })
  const events = entry?.events
  const [replay, setReplay] = useState<{ id: string; cursor: number; playing: boolean }>()
  const currentReplay = replay?.id === selected ? replay : undefined
  const count = events?.length ?? 0
  useEffect(() => {
    if (!currentReplay?.playing) return
    const timer = window.setInterval(() => setReplay(previous => {
      if (!previous || previous.id !== selected) return previous
      const cursor = Math.min(count, previous.cursor + 1)
      return { ...previous, cursor, playing: cursor < count }
    }), 700)
    return () => window.clearInterval(timer)
  }, [currentReplay?.playing, count, selected])
  const cursor = currentReplay?.cursor
  const visible = useMemo(() => (events ?? []).slice(0, cursor), [events, cursor])
  const lastResponse = [...visible].reverse().find(event => event.kind.startsWith('grievance.feedback.') || event.kind === 'officer.incident_resolution_reopened')
  const confirmed = selected.startsWith('INC-')
    ? currentReplay
      ? entry?.context.status === 'CLOSED' && cursor === count
      : entry?.context.status === 'CLOSED'
    : lastResponse?.kind === 'grievance.feedback.confirm'
  const flow = useMemo(() => workflow(visible, entry?.context.shielded ?? false, currentReplay ? null : entry?.context.status, currentReplay ? null : entry?.context.next_actor),
    [visible, entry?.context.shielded, entry?.context.status, entry?.context.next_actor, currentReplay])
  function select(value: string) {
    setFollowing(false)
    setReplay(undefined)
    const normalized = value.replace(/^#/, '').toUpperCase()
    if (normalized === selected) retry()
    navigate(path + '/' + encodeURIComponent(normalized))
  }
  function follow(enabled: boolean) {
    setFollowing(enabled)
    setReplay(undefined)
    if (!enabled && selected) navigate(path + '/' + encodeURIComponent(selected), { replace: true })
  }
  function play() {
    if (following) follow(false)
    setReplay({ id: selected, cursor: currentReplay?.cursor === count ? 0 : currentReplay?.cursor ?? 0,
      playing: !currentReplay?.playing })
  }
  function seek(position: number) {
    if (following) follow(false)
    setReplay({ id: selected, cursor: position, playing: false })
  }
  return <main className="telemetry-shell"><div className="telemetry-layout">
    <TelemetryStrip context={entry?.context} following={following}
      onFollow={follow} status={currentReplay ? 'Replay' : selected ? status : 'Ready'} />
    <p className="telemetry-page-description">Follow published reports, see who is responsible, and inspect the decisions behind each step.</p>
    <form className="telemetry-search" aria-label="Find a workflow" onSubmit={event => {
      event.preventDefault()
      const value = query.trim().replace(/^#/, '').toUpperCase()
      if (!/^(?:GRV-\d{4}-\d{1,10}|INC-\d{4}-(?:\d{1,10}|D\d{1,9})|ANON-[A-F0-9]{32})$/.test(value)) {
        setSearchError('Enter a complaint or incident number, such as GRV-2026-000076.')
        return
      }
      setSearchError('')
      select(value)
    }}>
      <label htmlFor="telemetry-search">Grievance or incident number</label>
      <div><input list="telemetry-published-cases" id="telemetry-search" value={query} maxLength={65} placeholder="GRV-2026-000076"
        aria-describedby="telemetry-search-help" aria-invalid={!!searchError}
        onChange={event => { setQuery(event.target.value); setSearchError('') }} />
        <button type="submit" className="telemetry-search-submit"><Search size={16} /> Open workflow</button></div>
      <datalist id="telemetry-published-cases">{[...new Set(recent?.cases.flatMap(item => item.incident_id ? [item.id,item.incident_id] : [item.id]))].map(value => <option key={value} value={value} />)}</datalist>
      <small id="telemetry-search-help">Only cases published for public viewing are available here.</small>
      {searchError && <p role="alert" className="telemetry-error">{searchError}</p>}
    </form>
    {recentError && <p role="status" className="telemetry-error">{recentError}</p>}
    {error && <div role="alert" className="telemetry-error">{error} <button onClick={retry}>Retry</button></div>}
    {!selected && <p className="telemetry-empty" role="status">{recent ? 'No cases are published yet. The diagram below shows the available workflow; select a published case to see its actual progress.' : 'Loading published cases…'}</p>}
    <details className="telemetry-architecture" aria-label="Current system architecture">
      <summary>How this workflow works <span>Intake → policy checks → work → review → citizen</span></summary>
      <p>Current guidelines set questions, routing, deadlines and privacy. Officer responsibility moves Duty Officer → Supervisor → Senior Officer → Addressal Officer when needed. Agent 1 may answer from an approved notice; field-work proof goes to the Judge, with Addressal approval for visual passes.</p>
    </details>
    <div className="telemetry-view-heading">
      <div><h2>{entry ? 'Case workflow & decision log' : 'System architecture'}</h2><p>{entry ? selected : 'Choose a published case to see its recorded activity.'}</p></div>
      <span className="telemetry-view-hint">Select a step to filter the log</span>
    </div>
    {filterStage && <div className="telemetry-stage-focus" role="status">
      <div><strong>{stageDetails[filterStage].title}</strong><p>{stageDetails[filterStage].detail}</p></div>
      <button type="button" onClick={() => filterByStage('')}><X size={15} aria-hidden="true" /> Clear filter</button>
    </div>}
      {entry && count > 0 && <div className="telemetry-replay" aria-label="Replay controls">
        <button type="button" onClick={play}>
          {currentReplay?.playing ? <Pause size={15} /> : <Play size={15} />}
          {currentReplay?.playing ? 'Pause replay' : 'Play replay'}
        </button>
        <label htmlFor="telemetry-replay-position">Event {currentReplay?.cursor ?? count} of {count}</label>
        <input id="telemetry-replay-position" type="range" min={0} max={count}
          value={currentReplay?.cursor ?? count}
          onChange={event => seek(+event.target.value)} />
        {currentReplay && <button type="button" onClick={() => setReplay(undefined)}>Jump to live</button>}
      </div>}
      <div className="telemetry-hud">
        <WorkflowGraph {...flow} addressalReview={flow.addressalReview || (!!entry && !currentReplay && ['READY_FOR_CENTRAL_APPROVAL', 'WORK_COMPLETED'].includes(entry.context.status))} confirmed={!!entry && !!confirmed} filterStage={filterStage}
          onFilter={stage => filterByStage(filterStage === stage ? '' : stage)} />
        <OperationsFeed key={selected} events={visible} replay={!!currentReplay}
          stage={filterStage} onStage={filterByStage} />
      </div>
  </div></main>
}
