// Shared domain types mirroring the Nivaran intake API contract.

export type Channel = 'WEB' | 'APP' | 'WHATSAPP'
export type LanguageCode = 'en' | 'hi' | 'mr'

export type DraftStatus =
  | 'DRAFT'
  | 'NEEDS_INFO'
  | 'AWAITING_CONFIRM'
  | 'SUBMITTED'
  | 'EXPIRED'

export type GrievanceStatus =
  | 'SUBMITTED'
  | 'IN_REVIEW'
  | 'RESOLVED'
  | 'DISPUTED'
  | 'CLOSED'

export type PrivacyMode = 'ANONYMOUS' | 'MASKED_RELAY' | 'IDENTIFIED'
export type Urgency = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
export type FeedbackDecision = 'CONFIRM' | 'DISPUTE'

export interface DraftCard {
  category_id: string | null
  category_label: string | null
  responsible_department_id: string | null
  broad_location_taluka: string | null
  broad_location_locality: string | null
  urgency: Urgency | null
  privacy_mode: PrivacyMode | null
  anon_relay_token: string | null
  scrubbed_summary: string | null
}

export interface DraftSessionResponse {
  draft_id: string
  status: DraftStatus
  loop_round: number
  /** Returned ONLY by /start. Keep in memory, never persist. */
  stream_token?: string
  draft_card: DraftCard
  questions: string[]
  missing_required_fields: string[]
  expires_at: string | null
}

export interface ConfirmResponse {
  grievance_id: string
  status: 'SUBMITTED'
  /** Shown ONCE. */
  receipt_token: string
  submitted_at: string
}

export interface GrievancePublic {
  grievance_id: string
  status: GrievanceStatus
  category_id: string | null
  category_label: string | null
  responsible_department_id: string | null
  broad_location_taluka: string | null
  priority: Urgency | string | null
  scrubbed_summary: string | null
  submitted_at: string | null
}

export interface Category {
  category_id: string
  label: string
  sensitive: boolean
}

export interface StartSessionBody {
  channel: Channel
  message_id: string
  text: string
  language_code: LanguageCode
  privacy_requested?: boolean
}

// --- Citizen authentication (/api/citizen) --------------------------------

/** Account profile — shape of GET /api/citizen/me. */
export interface CitizenAccount {
  citizen_id: string
  email: string
  is_verified: boolean
  created_at?: string | null
}

/** POST /api/citizen/login response. The JWT lives in `token`. */
export interface CitizenLoginResponse {
  token: string
  token_type: string
  expires_at: string
  citizen_id: string
  email: string
}

/** POST /api/citizen/signup response (no token — client logs in after). */
export interface CitizenSignupResponse {
  citizen_id: string
  email: string
  is_verified: boolean
}

/** One row of GET /api/citizen/grievances. */
export interface CitizenGrievance {
  grievance_id: string
  status: GrievanceStatus | string
  category_id: string | null
  category_label: string | null
  responsible_department_id: string | null
  broad_location_taluka: string | null
  priority: Urgency | string | null
  scrubbed_summary: string | null
  submitted_at: string | null
}
