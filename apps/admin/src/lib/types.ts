// ---------------------------------------------------------------------------
// Shared domain enums + LIVE API response types.
//
// The officer console is backed by the live Nivaran backend
// (services/api/routers/officer.py). These types mirror the exact JSON shapes
// returned by /api/officer/* and /api/reference/*. Keep in lock-step with the
// backend CHECK constraints (packages/contracts enums).
// ---------------------------------------------------------------------------

export type GrievanceStatus =
  | 'SUBMITTED'
  | 'IN_REVIEW'
  | 'RESOLVED'
  | 'DISPUTED'
  | 'REOPENED'
  | 'CLOSED'

/** Contract enum `Urgency`; surfaced in the UI as "priority". */
export type Priority = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'

export type PrivacyMode = 'ANONYMOUS' | 'MASKED_RELAY' | 'IDENTIFIED'

export const STATUS_VALUES: GrievanceStatus[] = [
  'SUBMITTED',
  'IN_REVIEW',
  'RESOLVED',
  'DISPUTED',
  'REOPENED',
  'CLOSED',
]

export const PRIORITY_VALUES: Priority[] = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']

// --- Bundled reference masters (fallback labels when the network is down) ----

export interface CategoryMaster {
  category_id: string
  category: string
  subcategory: string
  label: string
  sensitive: boolean
  identity_hiding: boolean
  auto_resolution_allowed: boolean
  default_priority: Priority
  responsible_department_id: string
}

export interface DepartmentMaster {
  department_id: string
  department_name: string
  is_real_contact: boolean
}

// --- Auth -------------------------------------------------------------------

export type OfficerRole = 'OFFICER' | 'SUPER_ADMIN_READONLY' | string

export interface LoginResponse {
  token: string
  role: OfficerRole
  department_id: string | null
  taluka_scope: string | null
  username: string
}

export interface Session {
  token: string
  role: OfficerRole
  department_id: string | null
  taluka_scope: string | null
  username: string
}

// --- Incident queue (#INC) : GET /api/officer/incidents ---------------------

export interface IncidentMember {
  grievance_id: string
  receipt_id: string
  status: GrievanceStatus
  routing_lane: string | null
  reason_code: string | null
  dispute_count: number
  sla_due_at: string | null
  assigned_officer: string | null
  context_health: string | null
  locked: boolean
}

export interface IncidentRow {
  incident_code: string
  status: string
  category_id: string
  department_id: string
  taluka_id: string | null
  member_count: number
  sla_deadline: string | null
  grievances: IncidentMember[]
}

// --- Direct / sensitive lane : GET /api/officer/direct-grievances -----------

export interface DirectGrievance {
  grievance_id: string
  receipt_id: string
  status: GrievanceStatus
  category_id: string
  responsible_department_id: string
  taluka_id: string | null
  sensitive: boolean
  identity_hiding: boolean
  dispute_count: number
  routing_lane: string | null
  routing_reason_code: string | null
  reason_code: string | null
  anon_relay_token: string | null
  sla_due_at: string | null
  assigned_officer: string | null
  context_health: string | null
  locked: boolean
}

// --- Case detail : GET /api/officer/grievances/{id} -------------------------

export interface CasePrecedent {
  grievance_id: string
  category_id: string
  resolution_text: string | null
  complaint_text: string | null
}

export interface CaseAuditEntry {
  actor: string
  actor_type: string
  action: string
  reason_code: string | null
  created_at: string | null
  /** Optional extras — rendered in the processing-logs viewer when present. */
  actor_id?: string | null
  metadata?: Record<string, unknown> | null
}

export interface IncidentLink {
  link_type: string
  confidence_score: number | null
  reason_code: string | null
  src_incident_code: string | null
  dst_incident_code: string | null
}

export interface CaseDetail {
  grievance_id: string
  receipt_id: string
  status: GrievanceStatus
  category_id: string
  department_id: string | null
  taluka_id: string | null
  complaint_text: string | null
  resolution_text: string | null
  routing_lane: string | null
  reason_code: string | null
  context_health: string | null
  sensitive: boolean
  identity_hiding: boolean
  anon_relay_token: string | null
  assigned_officer: string | null
  sla_due_at: string | null
  locked: boolean
  precedents: CasePrecedent[]
  rag_badge: string | null
  draft_note: string | null
  audit: CaseAuditEntry[]
  incident_links: IncidentLink[]
}

// --- Department tasks : GET /api/officer/grievances/{id}/tasks --------------

export type TaskStatus = 'pending' | 'in_progress' | 'done' | 'blocked'

export interface DepartmentTask {
  task_id: string
  department_id: string | null
  action_type: string | null
  status: TaskStatus
  assigned_officer: string | null
  due_at: string | null
  notes: string | null
  created_at: string | null
  updated_at: string | null
}

// --- Analytics : GET /api/officer/analytics ---------------------------------

export interface AnalyticsByDepartment {
  department_id: string | null
  n: number
  sla_breaches: number
  disputes: number
}
export interface AnalyticsByTaluka {
  taluka_id: string | null
  n: number
}
export interface AnalyticsDeptTaluka {
  department_id: string | null
  taluka_id: string | null
  n: number
  sla_breaches: number
}
export interface AnalyticsVolume {
  grievances?: number
  incidents?: number
  degraded_vector?: number
  sla_breaches?: number
}
export interface AnalyticsReason {
  reason_code: string
  n: number
}
export interface AnalyticsQueueHealth {
  status: string
  n: number
}

export interface Analytics {
  read_only: boolean
  by_department: AnalyticsByDepartment[]
  by_taluka: AnalyticsByTaluka[]
  dept_taluka: AnalyticsDeptTaluka[]
  volume: AnalyticsVolume
  escalations: AnalyticsReason[]
  queue_health: AnalyticsQueueHealth[]
  post_closure_spikes: number
}

// --- Reference data : GET /api/reference/* ----------------------------------

export interface RefCategory {
  category_id: string
  label: string
  sensitive: boolean
  identity_hiding: boolean
  department_id: string
}
export interface RefDepartment {
  department_id: string
  department_name: string
}
export interface RefTaluka {
  taluka_id: string
  taluka_name: string
}
