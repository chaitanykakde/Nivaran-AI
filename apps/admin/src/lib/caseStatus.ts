// ---------------------------------------------------------------------------
// ONE human-status model for the officer console.
//
// A grievance carries a pile of machine fields — status, routing_lane,
// routing_reason_code, context_health, locked, sensitive — plus raw audit
// codes (`resolution.ai_filed`, `comp3.routed`, …). An officer only needs to
// know, in plain words: where is this case, and what happens next.
//
// This module is the SINGLE place that turns those machine fields into
//   • a legible, traffic-light status  (humanStatus)
//   • a plain-words processing timeline (buildStages)
//   • friendly labels for the audit trail (auditLabel)
// Nothing else in the UI should re-interpret the raw codes.
// ---------------------------------------------------------------------------

import { prettify } from '../components/badges'
import type { Tone } from '../components/badges'

export interface HumanStatus {
  /** Stable key (useful for icons / tests). */
  key: string
  /** Plain-language label shown to the officer. */
  label: string
  /** Traffic-light tone (reuses the shared badge tone system). */
  tone: Tone
  /** One-line explanation of what this status means. */
  hint: string
}

/** Loose shape — both list rows and the case-detail record satisfy it. */
export interface StatusInput {
  status: string
  routing_lane?: string | null
  reason_code?: string | null
  locked?: boolean
  sensitive?: boolean
  identity_hiding?: boolean
  assigned_officer?: string | null
  draft_note?: string | null
}

/** Minimal department-task shape used by the status + timeline helpers. */
export interface DepartmentTaskLike {
  action_type: string | null
  status: string // pending | in_progress | done | blocked
}

const up = (s: string | null | undefined) => (s ?? '').toUpperCase()
const isAiLane = (lane?: string | null) => up(lane) === 'AI_LANE'
const isHumanLane = (lane?: string | null) => up(lane) === 'HUMAN_QUEUE'
const isInspection = (actionType: string | null | undefined) =>
  (actionType ?? '').toLowerCase().includes('inspect')

/**
 * THE mapping: machine fields (+ optional live department tasks) → one
 * plain-language status with a traffic-light tone.
 */
export function humanStatus(g: StatusInput, tasks?: DepartmentTaskLike[]): HumanStatus {
  const status = up(g.status)

  // 1. Terminal states win outright.
  if (status === 'CLOSED')
    return { key: 'closed', label: 'Closed', tone: 'green', hint: 'Case closed and archived.' }
  if (status === 'RESOLVED')
    return {
      key: 'resolved',
      label: 'Resolved',
      tone: 'green',
      hint: 'Corrective action recorded. Awaiting final closure.',
    }

  // 2. Dispute / reopen always need a human — surface loudly.
  if (status === 'DISPUTED')
    return {
      key: 'disputed',
      label: 'Disputed — needs review',
      tone: 'red',
      hint: 'The citizen disputed the outcome. Reopen to re-investigate.',
    }
  if (status === 'REOPENED')
    return {
      key: 'reopened',
      label: 'Reopened — in review',
      tone: 'amber',
      hint: 'Reopened after a dispute and back with an officer.',
    }

  // 3. Open case — the active department task is the most concrete signal.
  const activeTask = (tasks ?? []).find((t) => t.status === 'in_progress' || t.status === 'pending')
  if (activeTask) {
    if (activeTask.status === 'in_progress')
      return isInspection(activeTask.action_type)
        ? {
            key: 'inspection',
            label: 'Awaiting inspection',
            tone: 'amber',
            hint: 'A field inspection is underway. Mark it done when complete.',
          }
        : {
            key: 'dept_working',
            label: 'Department working',
            tone: 'amber',
            hint: 'The department is working the assigned task.',
          }
    return {
      key: 'assigned_dept',
      label: 'Assigned to department',
      tone: 'amber',
      hint: 'A department task was created and is waiting to be picked up.',
    }
  }

  // 4. Explicit escalation / human queue.
  if (up(g.reason_code) === 'ESCALATED')
    return {
      key: 'escalated',
      label: 'Escalated to authority',
      tone: 'amber',
      hint: 'Escalated for higher-authority review.',
    }
  if (status === 'IN_REVIEW' || isHumanLane(g.routing_lane) || g.locked)
    return {
      key: 'review',
      label: 'Awaiting officer review',
      tone: 'amber',
      hint: 'Queued for a human officer to review and act.',
    }

  // 5. Submitted + AI lane (or an AI draft present) = automated handling.
  if (isAiLane(g.routing_lane) || g.draft_note)
    return {
      key: 'ai',
      label: 'AI processing',
      tone: 'brand',
      hint: 'The AI agent is triaging and drafting the next step.',
    }

  // 6. Default: freshly submitted, not yet routed.
  return { key: 'new', label: 'New', tone: 'slate', hint: 'Newly submitted — not yet routed.' }
}

// ---------------------------------------------------------------------------
// Processing timeline — Submitted → Classified → (AI handling | Human review)
// → Department task → Inspection → Resolved, in plain words.
// ---------------------------------------------------------------------------

export type StageState = 'done' | 'current' | 'pending' | 'skipped'

export interface Stage {
  key: string
  label: string
  state: StageState
}

export function buildStages(g: StatusInput, tasks?: DepartmentTaskLike[]): Stage[] {
  const status = up(g.status)
  const resolved = status === 'RESOLVED' || status === 'CLOSED'
  const taskList = tasks ?? []
  const hasTask = taskList.length > 0
  const anyTaskDone = taskList.some((t) => t.status === 'done')
  const inspection = taskList.find((t) => isInspection(t.action_type))

  const isHuman =
    isHumanLane(g.routing_lane) ||
    !!g.locked ||
    status === 'DISPUTED' ||
    status === 'REOPENED' ||
    !!g.sensitive ||
    !!g.identity_hiding

  const handlingState: StageState = resolved || hasTask ? 'done' : 'current'
  const taskState: StageState = anyTaskDone || resolved ? 'done' : hasTask ? 'current' : 'pending'
  const inspectionState: StageState = inspection
    ? inspection.status === 'done'
      ? 'done'
      : 'current'
    : resolved
      ? 'skipped'
      : 'pending'
  const resolvedState: StageState = resolved ? 'done' : anyTaskDone ? 'current' : 'pending'

  return [
    { key: 'submitted', label: 'Submitted', state: 'done' },
    { key: 'classified', label: 'Classified', state: 'done' },
    { key: 'handling', label: isHuman ? 'Human review' : 'AI handling', state: handlingState },
    { key: 'task', label: 'Department task', state: taskState },
    { key: 'inspection', label: 'Inspection', state: inspectionState },
    { key: 'resolved', label: status === 'CLOSED' ? 'Closed' : 'Resolved', state: resolvedState },
  ]
}

// ---------------------------------------------------------------------------
// Audit-code → friendly label. Translates the raw action strings written to
// audit_logs into something an officer can read.
// ---------------------------------------------------------------------------

const AUDIT_LABELS: Record<string, string> = {
  'intake.received': 'Complaint received',
  'comp1.classified': 'Classified by AI',
  'comp2.enriched': 'Context enriched',
  'comp3.routed': 'Routed to department',
  'resolution.ai_filed': 'AI took the case',
  'resolution.create_task': 'Department task created',
  'resolution.notify': 'Citizen notified',
  'resolution.citizen_confirm': 'Citizen confirmed fix',
  'resolution.auto_close': 'Auto-closed by AI',
  'officer.assign': 'Assigned to department',
  'officer.resolve': 'Resolved by officer',
  'officer.reopen': 'Reopened for review',
  'officer.dispatch_field_team': 'Field team dispatched',
  'officer.task_status': 'Task status updated',
  'officer.reroute_department': 'Rerouted to another department',
  'officer.protected_review': 'Protected review started',
  'officer.request_evidence': 'Evidence requested',
  'officer.change_priority': 'Priority changed',
  'officer.escalate_to_authority': 'Escalated to authority',
}

export function auditLabel(action: string): string {
  const key = (action ?? '').toLowerCase()
  if (AUDIT_LABELS[key]) return AUDIT_LABELS[key]
  // Friendly fallback: drop the namespace, prettify the verb.
  const tail = key.includes('.') ? key.split('.').slice(1).join(' ') : key
  return prettify(tail || key || 'Event')
}

/** Friendly label for a task action_type (e.g. "inspection" → "Site inspection"). */
export function taskActionLabel(actionType: string | null | undefined): string {
  if (!actionType) return 'Department task'
  if (isInspection(actionType)) return 'Site inspection'
  return prettify(actionType)
}

/** Friendly label for a task status (pending | in_progress | done | blocked). */
export function taskStatusLabel(status: string): string {
  switch (status) {
    case 'in_progress':
      return 'In progress'
    case 'done':
      return 'Done'
    case 'blocked':
      return 'Blocked'
    case 'pending':
    default:
      return 'Pending'
  }
}

export function taskStatusTone(status: string): Tone {
  switch (status) {
    case 'done':
      return 'green'
    case 'blocked':
      return 'red'
    case 'in_progress':
    case 'pending':
    default:
      return 'amber'
  }
}
