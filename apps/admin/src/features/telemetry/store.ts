import { stages, type CaseContext, type NextActor, type Stage, type TelemetryEvent } from './types'

type Entry = { context: CaseContext; events: TelemetryEvent[] }
type Store = { selectedId: string; eventsByGrievance: Record<string, Entry> }
type Update =
  | { type: 'select'; id: string }
  | { type: 'clear'; id: string }
  | { type: 'load'; id: string; context: CaseContext; events: TelemetryEvent[] }
  | { type: 'context'; id: string; context: CaseContext }
  | { type: 'events'; id: string; events: TelemetryEvent[] }

export const emptyStore: Store = { selectedId: '', eventsByGrievance: {} }

export function mergeEvents(existing: TelemetryEvent[], incoming: TelemetryEvent[], id: string) {
  const events = new Map(existing.map(event => [event.event_id, event]))
  for (const event of incoming) {
    if (event.case_id === id && !events.has(event.event_id)) events.set(event.event_id, event)
  }
  return [...events.values()].sort((a, b) =>
    a.occurred_at.localeCompare(b.occurred_at) ||
    (BigInt(a.event_id) < BigInt(b.event_id) ? -1 : 1))
}

export function reduceTelemetry(state: Store, update: Update): Store {
  if (update.type === 'select') {
    return state.selectedId === update.id ? state : { selectedId: update.id, eventsByGrievance: {} }
  }
  if (state.selectedId !== update.id) return state
  if (update.type === 'clear') return { ...state, eventsByGrievance: {} }
  const previous = state.eventsByGrievance[update.id]
  if (update.type !== 'load' && !previous) return state
  const context = update.type === 'events' ? previous.context : update.context
  if (context.id !== update.id) return state
  const events = update.type === 'context' ? previous.events :
    mergeEvents(update.type === 'load' ? [] : previous.events, update.events, update.id)
  return { ...state, eventsByGrievance: { [update.id]: { context, events } } }
}

/** Pass liveStatus only for the live view; a replay must show the recorded events alone. */
export function workflow(events: TelemetryEvent[], shielded: boolean, liveStatus?: string | null, nextActor?: NextActor | null) {
  let activeStage: Stage | null = null
  let flag = shielded ? 'LOCKED' : null
  let lane: 'AI' | 'HUMAN' | null = shielded ? 'HUMAN' : null
  let revision = false
  let reopened = false
  let addressalReview = false
  let noticeResolution = false
  let humanApproved = false
  const visited = new Set<Stage>()
  for (const event of events) {
    if (event.channel === 'OUTBOX' || event.channel === 'EMAIL' || event.kind === 'sla.warning') continue
    if (event.transition === 'READY_FOR_CENTRAL_APPROVAL' || event.kind === 'judge.addressal_review') {
      addressalReview = true
      visited.add('JUDGE')
      continue
    }
    if (event.stage === 'CITIZEN') { addressalReview = false; revision = false }
    // A transfer withdraws the department's work and returns the case to Addressal.
    if (event.kind === 'officer.incident_transfer') {
      visited.add('PLANNER')
      activeStage = 'PLANNER'
      lane = 'HUMAN'
      revision = false
      addressalReview = false
      continue
    }
    if (event.transition === 'DISPUTE_REOPEN' || event.kind === 'officer.incident_resolution_reopened' ||
        event.kind === 'grievance.feedback.dispute') {
      visited.clear()
      activeStage = 'POLICY'
      visited.add(activeStage)
      if (!shielded) flag = 'DISPUTE_REOPEN'
      reopened = true
      addressalReview = false
      noticeResolution = false
      humanApproved = false
      lane = null
      revision = false
      continue
    }
    // Generic portal states stay in the feed. A department assignment and
    // citizen acknowledgement are workflow milestones in their own right.
    if (event.kind === 'portal.status' && event.stage !== 'CITIZEN' &&
        event.transition !== 'WAITING_ON_DEPT') continue
    if (event.kind === 'comp3.routed') {
      if (event.verdict === 'AI_LANE') lane = 'AI'
      if (event.verdict === 'HUMAN_QUEUE') {
        lane = 'HUMAN'
        if (!activeStage || stages.indexOf(activeStage) <= stages.indexOf('POLICY')) {
          activeStage = 'PLANNER'
        }
      }
    }
    if (event.kind === 'INCIDENT_PLANNER_REQUESTED' || event.kind === 'planner.apply' ||
        event.kind === 'planner.notice_resolution' || event.kind === 'planner.degraded') lane = 'AI'
    if (event.kind === 'officer.incident_dispatch' || event.kind === 'officer.incident_takeover' ||
        event.verdict === 'handoff_to_human') lane = 'HUMAN'
    if (event.kind === 'planner.notice_resolution') noticeResolution = true
    if (event.kind === 'officer.incident_dispatch' || event.kind === 'planner.apply') noticeResolution = false
    if (event.kind === 'officer.incident_approve_resolution') humanApproved = true
    if (event.stage === 'JUDGE' && event.verdict === 'PASS') revision = false
    if (event.stage === 'JUDGE' && event.verdict === 'REVISION_REQUESTED') {
      revision = true
      visited.add('JUDGE')
      activeStage = 'OPERATIONS'
      continue
    }
    if (event.stage !== 'POLICY' && event.kind !== 'portal.status') reopened = false
    visited.add(event.stage)
    if (!activeStage || stages.indexOf(event.stage) >= stages.indexOf(activeStage)) {
      activeStage = event.stage
    }
    if (!shielded && event.transition === 'DEGRADED') flag = 'DEGRADED'
    if (!shielded && flag === 'DISPUTE_REOPEN' && event.stage === 'PLANNER') flag = null
  }
  // Policy updates add routing events after the last work event. The recorded
  // case status decides who holds the case when those events lag behind it.
  const before = (stage: Stage) => !activeStage || stages.indexOf(activeStage) < stages.indexOf(stage)
  if (nextActor === 'ADDRESSAL' && liveStatus !== 'READY_FOR_CENTRAL_APPROVAL' && liveStatus !== 'WORK_COMPLETED') {
    activeStage = 'PLANNER'
    lane = 'HUMAN'
    visited.add('POLICY')
    reopened = false
  } else if (nextActor === 'AGENT_1') {
    activeStage = 'PLANNER'
    lane = 'AI'
    visited.add('POLICY')
  } else if (nextActor === 'DEPARTMENT') {
    activeStage = 'OPERATIONS'
    reopened = false
    addressalReview = false
  } else if (nextActor === 'JUDGE') {
    activeStage = 'JUDGE'
    visited.add('OPERATIONS')
  } else if (nextActor === 'CITIZEN') {
    activeStage = 'CITIZEN'
    addressalReview = false
  } else if ((liveStatus === 'WAITING_ON_DEPT' || liveStatus === 'PARTIALLY_RESOLVED') && before('OPERATIONS')) {
    activeStage = 'OPERATIONS'
    visited.add(activeStage)
    reopened = false
  } else if (['IN_REVIEW', 'DISPUTED', 'REOPENED'].includes(liveStatus ?? '') && before('OPERATIONS')) {
    // The backend always sends a disputed or reopened case to the human queue.
    activeStage = 'PLANNER'
    visited.add(activeStage)
    lane = 'HUMAN'
    if (liveStatus === 'IN_REVIEW') reopened = false
  }
  return { activeStage, visited, flag, lane, revision, reopened, addressalReview, noticeResolution, humanApproved }
}
