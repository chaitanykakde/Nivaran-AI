import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Play, Pause, Search } from 'lucide-react'
import type { Stage } from '../features/telemetry/types'
import { OperationsFeed } from '../features/telemetry/OperationsFeed'
import { TelemetryStrip } from '../features/telemetry/TelemetryStrip'
import { WorkflowGraph } from '../features/telemetry/WorkflowGraph'
import { workflow } from '../features/telemetry/store'
import { readRecentPage, useRecentCases, useTelemetryStream } from '../features/telemetry/useTelemetryStream'
import '../features/telemetry/telemetry.css'

const path = '/public/telemetry'

function WorkflowDirectory({ onSelect }: { onSelect: (id: string) => void }) {
  const [recent, setRecent] = useState<Awaited<ReturnType<typeof readRecentPage>>>()
  const [offset, setOffset] = useState(0)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const controller = useRef<AbortController>()
  async function load(start: number, signal: AbortSignal) {
    setPending(true)
    setError('')
    try {
      const next = await readRecentPage(start, signal)
      if (signal.aborted) return
      setRecent(current => ({ ...next, cases: start && current
        ? [...new Map([...current.cases, ...next.cases].map(item => [item.id, item])).values()]
        : next.cases }))
      setOffset(next.cases.length ? start + next.cases.length : next.total ?? start)
    } catch {
      if (!signal.aborted) setError('Could not load workflows. Try again.')
    } finally {
      if (!signal.aborted) setPending(false)
    }
  }
  useEffect(() => {
    const first = new AbortController()
    controller.current = first
    void load(0, first.signal)
    return () => first.abort()
  }, [])
  const total = recent?.total ?? recent?.cases.length ?? 0
  return <section aria-label="Published workflows" className="telemetry-directory">
    {error && <p role="alert">{error}</p>}
    {!recent && !error && <p role="status">Loading workflows…</p>}
    {recent && <>
      {recent.cases.length === 0 && <p>No workflows available.</p>}
      <ul>{recent.cases.map(item => <li key={item.id}><button type="button" onClick={() => onSelect(item.id)}>
        <span>{item.id}</span><small>{item.shielded ? 'Anonymous reference · ' : ''}{item.status.replace(/_/g, ' ').toLowerCase()}</small>
      </button></li>)}</ul>
      <nav aria-label="Workflow results">
        <span role="status">Showing {recent.cases.length} of {total}</span>
        {offset < total && <button type="button" disabled={pending} onClick={() => void load(offset, controller.current!.signal)}>
          {pending ? 'Loading…' : 'Load more'}
        </button>}
      </nav>
    </>}
    {error && !recent && <button type="button" disabled={pending} onClick={() => void load(0, controller.current!.signal)}>Retry</button>}
  </section>
}

export default function EvaluatorTelemetry() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const [query, setQuery] = useState(id)
  const [searchError, setSearchError] = useState('')
  const [directoryOpen, setDirectoryOpen] = useState(false)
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
        <button type="submit"><Search size={16} /> Open workflow</button></div>
      <datalist id="telemetry-published-cases">{[...new Set(recent?.cases.flatMap(item => item.incident_id ? [item.id,item.incident_id] : [item.id]))].map(value => <option key={value} value={value} />)}</datalist>
      <small id="telemetry-search-help">Protected and confidential reports appear under anonymous references. Browse workflows to see them.</small>
      {searchError && <p role="alert" className="telemetry-error">{searchError}</p>}
    </form>
    <details className="telemetry-architecture" open={directoryOpen}
      onToggle={event => setDirectoryOpen(event.currentTarget.open)}>
      <summary>Browse all published workflows</summary>
      {directoryOpen && <WorkflowDirectory onSelect={value => { select(value); setDirectoryOpen(false) }} />}
    </details>
    {recentError && <p role="status" className="telemetry-error">{recentError}</p>}
    {error && <div role="alert" className="telemetry-error">{error} <button onClick={retry}>Retry</button></div>}
    {!selected && <p className="telemetry-empty" role="status">{recent ? 'No cases are published yet. The diagram below shows the available workflow; select a published case to see its actual progress.' : 'Loading published cases…'}</p>}
    <details className="telemetry-architecture" aria-label="Current system architecture">
      <summary>How this workflow works <span>Intake → policy checks → work → review → citizen</span></summary>
      <p>Current guidelines set questions, routing, deadlines and privacy. Officer responsibility moves Duty Officer → Supervisor → Senior Officer → Addressal Officer when needed. Agent 1 may answer from an approved notice; field-work proof goes to the Judge, with Addressal approval for visual passes.</p>
    </details>
    {!entry && <WorkflowGraph {...flow} confirmed={false} filterStage={filterStage} onFilter={filterByStage} />}
    {entry && <>
      {!currentReplay && !!entry.context.department_work?.length && <section className="telemetry-architecture" aria-label="Department work">
        <strong>{entry.context.department_work.reduce((total, row) => total + row.count, 0)} department work orders</strong>
        <p>{entry.context.department_work.map(row => `${row.count} ${row.status.replace(/_/g, ' ').toLowerCase()}`).join(' · ')}</p>
      </section>}
      {count > 0 && <div className="telemetry-replay" aria-label="Replay controls">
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
        <WorkflowGraph key={selected} {...flow} addressalReview={flow.addressalReview || (!currentReplay && ['READY_FOR_CENTRAL_APPROVAL', 'WORK_COMPLETED'].includes(entry.context.status))} confirmed={confirmed} filterStage={filterStage}
          caseId={entry.context.id} events={visible}
          onOpenGuide={() => setReplay(previous => previous?.id === selected && previous.playing ? { ...previous, playing: false } : previous)}
          onFilter={stage => filterByStage(filterStage === stage ? '' : stage)} />
        <OperationsFeed key={selected} events={visible} replay={!!currentReplay}
          stage={filterStage} onStage={filterByStage} />
      </div>
    </>}
  </div></main>
}
