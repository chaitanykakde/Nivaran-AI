/** Wire types only. The server validates IDs against the selected policy snapshot. */
export type CategoryId = string;
export type DepartmentId = string;
export type PolicyVersion = string;
export type PolicyAnswer = string | boolean | number;

export type PolicyFieldDefinition = {
  field_id: string;
  prompt: string;
  type: "text" | "integer" | "boolean" | "enum";
  constraint: string;
};

export type PolicyFieldError = {
  field_id: string;
  code: "missing" | "invalid";
};

export type PolicyDraftMetadata = {
  policy_version?: PolicyVersion | null;
  field_definitions?: PolicyFieldDefinition[];
  policy_answers?: Record<string, PolicyAnswer | null>;
  field_errors?: PolicyFieldError[];
};

export type PolicyDecision = {
  policy_version: PolicyVersion;
  category_id: CategoryId;
  department_id: DepartmentId;
  taluka: string;
  sla_days: number;
  sensitive: boolean;
  identity_hiding: boolean;
  auto_resolution_allowed: boolean;
  requires_review: boolean;
  mask_identity: boolean;
  required_fields: string[];
  evidence_mode: "original" | "before_after" | "officer_note";
  escalation_hours: [number, number];
  matched_local_rule: boolean;
};

/** Assessment only: no citizen answer values and no closure permission. */
export type PolicyEvaluation = PolicyDecision & {
  snapshot_checksum: string;
  department_name: string;
  default_assignee: string;
  mock_webhook_id: string;
  submitted_on: string;
  submitted_at: string | null;
  due_date: string;
  sla_due_at: string | null;
  overdue: boolean | null;
  privacy_mode: "ANONYMOUS" | "IDENTIFIED" | "MASKED_RELAY";
  routing_lane: "AI_LANE" | "HUMAN_QUEUE";
  reason_code: string;
  review_reasons: string[];
  field_definitions: PolicyFieldDefinition[];
  field_errors: PolicyFieldError[];
  missing_fields: string[];
  invalid_fields: string[];
  answer_error: "invalid_answers_json" | "answers_must_be_object" | null;
  answers_complete: boolean;
  evidence_requirements: Array<
    "original_safeguards" | "before_photo" | "after_photo" | "officer_work_note"
  >;
  closure_authorized: false;
};
