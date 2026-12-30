import { useVirtualizer } from '@tanstack/react-virtual'
import { ChevronDown, CirclePause, Play } from 'lucide-react'
import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { CSSProperties } from 'react'
import { stageDetails } from './stageDetails'
import { stages, type Stage, type TelemetryEvent } from './types'

const actorNames = {
  AI_SYSTEM: 'AI',
  SYSTEM: 'System',
  HUMAN_OFFICER: 'Officer',
  CITIZEN: 'Citizen',
}
const descriptions: Record<string, string> = {
  AI_LANE: 'Sent to AI planning',
  HUMAN_QUEUE: 'Sent to officer review',
  ELIGIBLE_AUTO: 'Eligible for AI handling',
  PLANNER_ADMITTED: 'Eligible for AI planning',
  PASS: 'Work passed verification',
  REVISION_REQUESTED: 'More evidence needed',
  NOVEL_CASE: 'No close precedent found',
  DEGRADED_VECTOR: 'Similar-case search unavailable',
  SANDBOXED: 'Test dispatch recorded',
  RECORDED: 'Status recorded',
  PENDING: 'Waiting',
  SENT: 'Processed',
  FAILED: 'Dispatch failed',
  DELIVERED: 'Delivered',
  AWAITING_CONFIRM: 'Ready for review',
  NEEDS_INFO: 'More information needed',
  open_department_work_order: 'Department work order created',
  open_joint_work_order: 'Joint work order created',
  handoff_to_human: 'Handed to an officer',
}
const display = (value: string) => descriptions[value] ?? value.replace(/_/g, ' ').toLowerCase()

function Decision({ event, order }: { event: TelemetryEvent; order: number }) {
  const Icon = stageDetails[event.stage].icon
  const outcome = event.verdict ? display(event.verdict) : event.dispatch_status ? display(event.dispatch_status) : null
  const details = [
    event.model && ['Model', event.model],
    ['Confidence', event.confidence === null ? 'Unavailable' : Math.round(event.confidence * 100) + '%'],
    event.policy_rule && ['Rule', display(event.policy_rule) + ' · ' + event.policy_rule],
    event.channel && ['Channel', event.channel.toLowerCase()],
    event.retrieval && ['Search', display(event.retrieval)],
    event.precedent_ids.length > 0 && ['Similar cases', event.precedent_ids.join(', ')],
  ].filter((detail): detail is string[] => Array.isArray(detail))
  return <article className="telemetry-entry" style={{ '--event-delay': `${Math.min(order, 4) * 35}ms` } as CSSProperties}>
    <span className="telemetry-entry-icon" aria-hidden="true"><Icon size={18} /></span>
    <div className="telemetry-entry-body">
      <div className="telemetry-event-meta"><strong>{stageDetails[event.stage].title}</strong>
        <span>{actorNames[event.actor]}</span>
        <time dateTime={event.occurred_at}>{new Date(event.occurred_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</time>
      </div>
      <p>{event.summary}</p>
      {(outcome || event.retrieval) && <div className="telemetry-outcomes">
        {outcome && <span className="telemetry-outcome">{outcome}</span>}
        {event.retrieval && <span className="telemetry-outcome">{display(event.retrieval)}</span>}
      </div>}
      {(event.actor === 'AI_SYSTEM' || details.length > 1) && <details className="telemetry-event-details">
        <summary>Decision details <ChevronDown size={13} /></summary>
        <dl>{details.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
      </details>}
    </div>
  </article>
}

export function OperationsFeed({ events, replay, stage, onStage }: {
  events: TelemetryEvent[]; replay: boolean; stage: Stage | ''; onStage: (stage: Stage | '') => void
}) {
  const [paused, setPaused] = useState<{ stage: Stage | ''; events: TelemetryEvent[] }>()
  const scroll = useRef<HTMLDivElement>(null)
  const filtered = useMemo(() => events.filter(event => !stage || event.stage === stage), [events, stage])
  const isPaused = !replay && paused?.stage === stage
  const visible = isPaused ? paused.events : filtered
  const virtual = useVirtualizer({
    count: visible.length, getScrollElement: () => scroll.current,
    estimateSize: () => 119, overscan: 5, getItemKey: index => visible[index].event_id,
  })
  useLayoutEffect(() => {
    if (!isPaused && scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight
  }, [visible.length, isPaused, replay, stage])
  function pause() {
    if (isPaused) setPaused(undefined)
    else setPaused({ stage, events: filtered })
  }
  return <section className="telemetry-panel telemetry-feed" aria-label="Decision log">
    <header><div><h2>What happened</h2><p>{filtered.length} recorded {filtered.length === 1 ? 'event' : 'events'}</p></div>
      <div className="telemetry-filters">
        <select aria-label="Filter by stage" value={stage}
          onChange={event => { onStage(event.target.value as Stage | ''); setPaused(undefined) }}>
          <option value="">All stages</option>{stages.map(value => <option key={value} value={value}>{stageDetails[value].title}</option>)}
        </select>
        {!replay && <button type="button" className="telemetry-icon-button" onClick={pause} aria-label={isPaused ? 'Resume feed' : 'Pause feed'}
          title={isPaused ? 'Resume feed' : 'Pause feed'}>
          {isPaused ? <Play size={16} /> : <CirclePause size={17} />}
        </button>}
      </div>
    </header>
    {isPaused && filtered.length > visible.length && <button type="button" className="telemetry-new-events" onClick={pause}>
      {filtered.length - visible.length} new events · Resume
    </button>}
    <div ref={scroll} tabIndex={0} aria-label="Decision and operations timeline" className="telemetry-feed-scroll"
      onWheel={event => { if (event.deltaY < 0 && !replay && !isPaused) pause() }}
      onKeyDown={event => { if (['ArrowUp', 'PageUp', 'Home'].includes(event.key) && !replay && !isPaused) pause() }}>
      {!visible.length && <p className="telemetry-empty">No events recorded for this view yet.</p>}
      {!!visible.length && <ol className="telemetry-log-list" style={{ height: virtual.getTotalSize() }}>
        {virtual.getVirtualItems().map(item => <li key={item.key} data-index={item.index} ref={virtual.measureElement}
          style={{ transform: 'translateY(' + item.start + 'px)' }}>
          <Decision event={visible[item.index]} order={item.index} />
        </li>)}
      </ol>}
    </div>
  </section>
}
