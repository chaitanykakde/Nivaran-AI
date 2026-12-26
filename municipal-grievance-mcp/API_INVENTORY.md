# API inventory

Source: FastAPI OpenAPI generated from phase-2-test f4241d5. Full types and responses: openapi.backend.json. No ward API exists.

| Method | Endpoint | Request / parameters | Response | Authentication |
|---|---|---|---|---|
| GET | `/health` | `{}` | Health | Public / rate limited |
| POST | `/api/intake/session/start` | `{"$ref": "#/components/schemas/StartSessionRequest"}` | Start Session | Public / rate limited |
| POST | `/api/intake/session/{draft_id}/reply` | `draft_id, stream_token {"$ref": "#/components/schemas/ReplyRequest"}` | Reply | Draft stream capability |
| PATCH | `/api/intake/session/{draft_id}/edit` | `draft_id, stream_token {"$ref": "#/components/schemas/EditRequest"}` | Edit | Draft stream capability |
| POST | `/api/intake/session/{draft_id}/confirm` | `draft_id, stream_token {}` | Confirm | Draft stream capability |
| POST | `/api/intake/session/{draft_id}/location` | `draft_id, stream_token {"$ref": "#/components/schemas/LocationShareRequest"}` | Share Location | Draft stream capability |
| POST | `/api/intake/session/{draft_id}/attachments` | `draft_id, stream_token {"$ref": "#/components/schemas/Body_upload_attachment_api_intake_session__draft_id__attachments_post"}` | Upload Attachment | Draft stream capability |
| POST | `/api/intake/session/{draft_id}/attachments/skip` | `draft_id, stream_token {}` | Skip Attachments | Draft stream capability |
| POST | `/api/intake/session/{draft_id}/attachments/done` | `draft_id, stream_token {}` | Finish Attachments | Draft stream capability |
| DELETE | `/api/intake/session/{draft_id}/attachments/{attachment_id}` | `draft_id, attachment_id, stream_token {}` | Delete Attachment | Draft stream capability |
| POST | `/intake/{draft_id}/location` | `draft_id, stream_token {"$ref": "#/components/schemas/LocationShareRequest"}` | Share Location Alias | Draft stream capability |
| POST | `/intake/{draft_id}/attachments` | `draft_id, stream_token {"$ref": "#/components/schemas/Body_upload_attachment_alias_intake__draft_id__attachments_post"}` | Upload Attachment Alias | Draft stream capability |
| POST | `/intake/{draft_id}/attachments/done` | `draft_id, stream_token {}` | Finish Attachments Alias | Draft stream capability |
| DELETE | `/intake/{draft_id}/attachments/{attachment_id}` | `draft_id, attachment_id, stream_token {}` | Delete Attachment Alias | Draft stream capability |
| GET | `/api/attachments/{attachment_id}` | `attachment_id, stream_token, token, receipt_token {}` | Preview Attachment | Public / rate limited |
| GET | `/attachments/{attachment_id}` | `attachment_id, stream_token, token, receipt_token {}` | Preview Attachment Alias | Public / rate limited |
| GET | `/api/grievances/{grievance_id}` | `grievance_id {}` | Get Status | Public; feedback requires receipt or owner JWT |
| POST | `/api/grievances/{grievance_id}/feedback` | `grievance_id, is_authenticated {"$ref": "#/components/schemas/FeedbackRequest"}` | Feedback | Public; feedback requires receipt or owner JWT |
| POST | `/api/citizen/signup` | `{"$ref": "#/components/schemas/SignupRequest"}` | Signup | Public / rate limited |
| POST | `/api/citizen/login` | `{"$ref": "#/components/schemas/routers__citizen__LoginRequest"}` | Login | Public / rate limited |
| POST | `/api/citizen/logout` | `authorization {}` | Logout | Citizen JWT |
| POST | `/api/citizen/password-reset/request` | `{"$ref": "#/components/schemas/ResetRequest"}` | Password Reset Request | Public / rate limited |
| POST | `/api/citizen/password-reset/confirm` | `{"$ref": "#/components/schemas/ResetConfirmRequest"}` | Password Reset Confirm | Public / rate limited |
| POST | `/api/citizen/verify-email/confirm` | `{"$ref": "#/components/schemas/VerifyConfirmRequest"}` | Verify Email Confirm | Public / rate limited |
| GET | `/api/citizen/me` | `authorization {}` | Me | Citizen JWT |
| GET | `/api/citizen/grievances` | `authorization {}` | My Grievances | Citizen JWT |
| POST | `/api/citizen/grievances/{grievance_id}/claim` | `grievance_id, authorization {"$ref": "#/components/schemas/ClaimRequest"}` | Claim Grievance | Citizen JWT |
| POST | `/api/intake/agent/analyze` | `{"$ref": "#/components/schemas/AnalyzeRequest"}` | Analyze | Public / rate limited |
| GET | `/api/admin/grievances/{grievance_id}` | `grievance_id, authorization {}` | Officer View | Scoped officer JWT |
| POST | `/api/admin/grievances/{grievance_id}/reopen` | `grievance_id, authorization {}` | Reopen | Scoped officer JWT |
| POST | `/api/officer/login` | `{"$ref": "#/components/schemas/routers__officer__LoginRequest"}` | Login | Scoped officer JWT |
| GET | `/api/officer/incidents` | `authorization {}` | Incident Queue | Scoped officer JWT |
| GET | `/api/officer/direct-grievances` | `include_ai, authorization {}` | Direct Queue | Scoped officer JWT |
| GET | `/api/officer/cases` | `view, q, status, category_id, department_id, taluka_id, limit, offset, authorization {}` | Case History | Scoped officer JWT |
| PATCH | `/api/officer/grievances/{grievance_id}` | `grievance_id, authorization {"$ref": "#/components/schemas/CaseEditRequest"}` | Edit Case | Scoped officer JWT |
| GET | `/api/officer/grievances/{grievance_id}` | `grievance_id, authorization {}` | Case Detail | Scoped officer JWT |
| POST | `/api/officer/grievances/{grievance_id}/resolve` | `grievance_id, authorization {"$ref": "#/components/schemas/ResolveRequest"}` | Resolve One | Scoped officer JWT |
| POST | `/api/officer/incidents/{incident_code}/close` | `incident_code, authorization {"$ref": "#/components/schemas/ResolveRequest"}` | Close Incident | Scoped officer JWT |
| GET | `/api/officer/analytics` | `authorization {}` | Analytics | Scoped officer JWT |
| DELETE | `/api/officer/analytics` | `authorization {}` | Analytics Write | Scoped officer JWT |
| PATCH | `/api/officer/analytics` | `authorization {}` | Analytics Write | Scoped officer JWT |
| POST | `/api/officer/analytics` | `authorization {}` | Analytics Write | Scoped officer JWT |
| POST | `/api/officer/grievances/{grievance_id}/assign` | `grievance_id, authorization {"$ref": "#/components/schemas/AssignRequest"}` | Assign One | Scoped officer JWT |
| POST | `/api/officer/grievances/{grievance_id}/reopen` | `grievance_id, authorization {}` | Reopen One | Scoped officer JWT |
| GET | `/api/officer/grievances/{grievance_id}/tasks` | `grievance_id, authorization {}` | List Tasks | Scoped officer JWT |
| POST | `/api/officer/grievances/{grievance_id}/dispatch` | `grievance_id, authorization {"$ref": "#/components/schemas/DispatchRequest"}` | Dispatch Field Team | Scoped officer JWT |
| POST | `/api/officer/tasks/{task_id}/status` | `task_id, authorization {"$ref": "#/components/schemas/TaskStatusRequest"}` | Set Task Status | Scoped officer JWT |
| POST | `/api/officer/grievances/{grievance_id}/reroute-department` | `grievance_id, authorization {"$ref": "#/components/schemas/RerouteDepartmentRequest"}` | Reroute Department | Scoped officer JWT |
| POST | `/api/officer/grievances/{grievance_id}/protected-review` | `grievance_id, authorization {}` | Start Protected Review | Scoped officer JWT |
| GET | `/api/officer/grievances/{grievance_id}/masked-contact` | `grievance_id, authorization {}` | Masked Citizen Contact | Scoped officer JWT |
| POST | `/api/officer/grievances/{grievance_id}/request-evidence` | `grievance_id, authorization {"$ref": "#/components/schemas/EvidenceRequest"}` | Request Evidence | Scoped officer JWT |
| POST | `/api/officer/grievances/{grievance_id}/priority` | `grievance_id, authorization {"$ref": "#/components/schemas/PriorityRequest"}` | Change Priority | Scoped officer JWT |
| POST | `/api/officer/grievances/{grievance_id}/escalate` | `grievance_id, authorization {"$ref": "#/components/schemas/EscalateRequest"}` | Escalate To Authority | Scoped officer JWT |
| POST | `/api/officer/grievances/{grievance_id}/resolution-proof` | `grievance_id, authorization {"$ref": "#/components/schemas/Body_upload_resolution_proof_api_officer_grievances__grievance_id__resolution_proof_post"}` | Upload Resolution Proof | Scoped officer JWT |
| POST | `/api/officer/grievances/{grievance_id}/close` | `grievance_id, authorization {"$ref": "#/components/schemas/HumanCloseRequest"}` | Human Close | Scoped officer JWT |
| GET | `/api/officer/audit-log` | `days, limit, authorization {}` | Audit Log | Scoped officer JWT |
| GET | `/api/officer/audit-groups` | `days, limit, authorization {}` | Audit Groups | Scoped officer JWT |
| GET | `/api/officer/audit-export.csv` | `days, authorization {}` | Audit Export | Scoped officer JWT |
| GET | `/api/officer/events` | `authorization {}` | Officer Events | Scoped officer JWT |
| GET | `/api/reference/talukas` | `{}` | Talukas | Public / rate limited |
| GET | `/api/reference/categories` | `{}` | Categories | Public / rate limited |
| GET | `/api/reference/departments` | `{}` | Departments | Public / rate limited |
| GET | `/api/speech/status` | `{}` | Speech Status | Public / rate limited |
| POST | `/api/speech/stt` | `{}` | Speech To Text | Public / rate limited |
| POST | `/api/speech/tts` | `{"$ref": "#/components/schemas/TtsRequest"}` | Text To Speech | Public / rate limited |
