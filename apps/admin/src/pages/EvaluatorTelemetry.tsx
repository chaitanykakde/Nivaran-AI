import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Play, Pause } from 'lucide-react'
import type { Stage } from '../features/telemetry/types'
import { OperationsFeed } from '../features/telemetry/OperationsFeed'
import { TelemetryStrip } from '../features/telemetry/TelemetryStrip'
import { WorkflowGraph } from '../features/telemetry/WorkflowGraph'
import { workflow } from '../features/telemetry/store'
import { useRecentCases, useTelemetryStream } from '../features/telemetry/useTelemetryStream'
import '../features/telemetry/telemetry.css'

const path = '/public/telemetry'

export default function EvaluatorTelemetry() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const [following, setFollowing] = useState(!id)
  const { recent, error: recentError } = useRecentCases(following)
  const newest = recent?.cases[0]?.id
  const selected = (following ? newest ?? id : id).replace(/^#/, '').toUpperCase()
  const { entry, status, error, retry } = useTelemetryStream(selected)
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
  const flow = useMemo(() => workflow(visible, entry?.context.shielded ?? false), [visible, entry?.context.shielded])
  function select(value: string) {
    setFollowing(false)
    setReplay(undefined)
    navigate(path + '/' + encodeURIComponent(value.replace(/^#/, '').toUpperCase()))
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
    <TelemetryStrip recent={recent} context={entry?.context} selected={selected} following={following}
      onFollow={follow} onSelect={select} status={currentReplay ? 'Replay' : selected ? status : 'Ready'} />
    {recentError && <p role="status" className="telemetry-error">{recentError}</p>}
    {error && <div role="alert" className="telemetry-error">{error} <button onClick={retry}>Retry</button></div>}
    {!selected && <p className="telemetry-empty" role="status">{recent ? 'No cases are published yet.' : 'Loading published cases…'}</p>}
    {entry && <>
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
        <WorkflowGraph {...flow} addressalReview={flow.addressalReview || (!currentReplay && entry.context.status === 'READY_FOR_CENTRAL_APPROVAL')} confirmed={lastResponse?.kind === 'grievance.feedback.confirm'} filterStage={filterStage}
          onFilter={stage => filterByStage(filterStage === stage ? '' : stage)} />
        <OperationsFeed key={selected} events={visible} replay={!!currentReplay}
          stage={filterStage} onStage={filterByStage} />
      </div>
    </>}
  </div></main>
}
