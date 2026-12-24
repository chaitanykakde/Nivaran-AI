// ---------------------------------------------------------------------------
// Shared domain types — mirror docs/ADMIN_DASHBOARD_ARCHITECTURE.md §6 and
// packages/contracts/nivaran_contracts/enums.py (the source of truth).
// Keep these string unions in lock-step with the backend CHECK constraints.
// ---------------------------------------------------------------------------

export type GrievanceStatus =
  | 'SUBMITTED'
  | 'IN_REVIEW'
  | 'RESOLVED'
  | 'DISPUTED'
  | 'CLOSED'

/** The architecture doc calls this `priority`; the contract enum is `Urgency`. */
export type Priority = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'

export type PrivacyMode = 'ANONYMOUS' | 'MASKED_RELAY' | 'IDENTIFIED'

/** C001..C030 */
export type CategoryId = string
/** D001..D020 (D020 = routing fallback) */
export type DepartmentId = string

export interface CategoryMaster {
  category_id: CategoryId
  category: string
  subcategory: string
  /** Human label = `${category} — ${subcategory}` (precomputed). */
  label: string
  sensitive: boolean
  identity_hiding: boolean
  /** When false, Resolve/Close are policy-locked (human review required). */
  auto_resolution_allowed: boolean
  default_priority: Priority
  responsible_department_id: DepartmentId
}

export interface DepartmentMaster {
  department_id: DepartmentId
  department_name: string
  is_real_contact: boolean
}

export type AuditActor = 'AI_SYSTEM' | 'officer'

export interface AuditEntry {
  id: string
  actor: AuditActor
  /** e.g. "grievance.committed", "assigned", "grievance.reopened". */
  action: string
  /** Human-readable one-liner for the timeline. */
  detail?: string
  model_meta?: Record<string, unknown> | null
  scrubbed_input?: string | null
  created_at: string // ISO
}

export interface Precedent {
  grievance_id: string
  similarity: number // 0..1
  category_label: string
  taluka: string
  status: GrievanceStatus
  resolution_note?: string
}

/** Full case record — superset of the list row + detail fields (§5b.1/§5b.2). */
export interface Grievance {
  grievance_id: string // GRV-YYYY-NNNNNN
  status: GrievanceStatus
  category_id: CategoryId
  category_label: string
  responsible_department_id: DepartmentId
  department_name: string
  priority: Priority
  privacy_mode: PrivacyMode
  broad_location_taluka: string
  broad_location_locality: string | null
  scrubbed_summary: string
  sensitive: boolean
  identity_hiding: boolean
  /** True ⇒ mandatory human review; auto-resolve/close disabled (policy lock). */
  human_review: boolean
  assigned_officer: string | null
  anon_relay_token: string | null // ANON-xxx when masked
  sla_due_at: string | null
  resolved_at: string | null
  resolution_text: string | null
  incident_id: string | null
  langfuse_trace_url: string | null
  submitted_at: string
  updated_at: string
  audit: AuditEntry[]
  precedents: Precedent[]
}

export interface Incident {
  incident_id: string // INC-YYYY-NNNNNN
  category_id: CategoryId
  category_label: string
  taluka: string
  size: number
  member_ids: string[]
  created_at: string
}

// --- Dashboard stats (§5b.10) ----------------------------------------------

export interface StatsResponse {
  by_status: Record<GrievanceStatus, number>
  by_category: { category_id: CategoryId; label: string; count: number }[]
  by_department: { department_id: DepartmentId; label: string; count: number }[]
  human_review_queue: number
  sla_breaches: number
  trend: { date: string; submitted: number; resolved: number }[]
  totals: { grievances: number; incidents: number }
}

// --- List query + pagination envelope (§5b.1, "Common") --------------------

export interface GrievanceListFilters {
  status?: GrievanceStatus
  category_id?: CategoryId
  department_id?: DepartmentId
  taluka?: string
  priority?: Priority
  human_review?: boolean
  q?: string
  date_from?: string
  date_to?: string
  sort?: string // e.g. "-submitted_at"
  page?: number
  page_size?: number
}

export interface Paginated<T> {
  items: T[]
  page: number
  page_size: number
  total: number
}

/** Compact row for the grievances table (§5b.1). */
export interface GrievanceRow {
  grievance_id: string
  status: GrievanceStatus
  category_id: CategoryId
  category_label: string
  department_id: DepartmentId
  department_name: string
  priority: Priority
  broad_location_taluka: string
  sensitive: boolean
  human_review: boolean
  incident_id: string | null
  submitted_at: string
  updated_at: string
}

export const STATUS_VALUES: GrievanceStatus[] = [
  'SUBMITTED',
  'IN_REVIEW',
  'RESOLVED',
  'DISPUTED',
  'CLOSED',
]

export const PRIORITY_VALUES: Priority[] = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']
