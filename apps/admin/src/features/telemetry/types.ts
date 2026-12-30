export const stages = ['INTAKE', 'ENRICHMENT', 'POLICY', 'PLANNER', 'OPERATIONS', 'JUDGE', 'CITIZEN'] as const
export type Stage = typeof stages[number]

export interface TelemetryEvent {
  version: 1
  event_id: string
  case_id: string
  occurred_at: string
  stage: Stage
  kind: string
  actor: 'AI_SYSTEM' | 'SYSTEM' | 'HUMAN_OFFICER' | 'CITIZEN'
  summary: string
  transition: string | null
  model: string | null
  confidence: number | null
  policy_rule: string | null
  verdict: string | null
  precedent_ids: string[]
  retrieval: string | null
  channel: string | null
  dispatch_status: string | null
}

export type NextActor = "ADDRESSAL" | "AGENT_1" | "DEPARTMENT" | "JUDGE" | "CITIZEN"

export interface CaseContext {
  next_actor?: NextActor | null
  department_work?: { status: string; count: number }[]
  id: string
  incident_id: string | null
  status: string
  shielded: boolean
  taluka: string | null
  landmark: string | null
  cluster_count: number | null
  sla_deadline: string | null
  submitted_at: string | null
  trace_url: string | null
}

export interface Snapshot {
  case: CaseContext
  events: TelemetryEvent[]
  high_water: string
  next_cursor: string | null
}

export interface Recent {
  total?: number
  cases: CaseContext[]
  metrics: {
    window_minutes: number
    throughput: number
    active_grievances: number
    active_incidents: number
    sla_risk: string
  }
}
