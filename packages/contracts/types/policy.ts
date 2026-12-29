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
  policy_answers?: Record<string, PolicyAnswer>;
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
