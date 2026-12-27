# Nivaran AI — resume, application and interview context

Source snapshot: `phase-2-test`, commit `e6df079`. This summary was checked against the current source, deployment configuration and recorded tests. It describes project capabilities, not a claim that one contributor authored every component.

## Project identity

**Name:** Nivaran AI — Agentic Municipal Grievance Management Platform

**Domain:** civic technology, citizen services, workflow automation and accountable AI.

**Purpose:** Help citizens report civic problems in natural language, turn incomplete complaints into reviewable structured grievances, support responsible assignment and resolution, and let citizens track and verify the outcome.

**Context:** Designed around Nanded citizen services. The current citizen-facing branding is “Nanded City Municipal Corporation.” Use “municipal grievance platform for Nanded” in applications; do not imply a government employment relationship, official procurement or city-wide production adoption without separate evidence.

**Repository:** https://github.com/chaitanykakde/Nivaran-AI

**Citizen website:** https://dq8boqvd8dkmu.cloudfront.net/

**Officer/admin website:** https://d397u3xd8kh7nq.cloudfront.net/

**MCP endpoint:** https://dq8boqvd8dkmu.cloudfront.net/mcp

These are recorded project URLs. Availability, connected accounts and platform eligibility can change.

## Ready-to-use descriptions

### One line

An AWS-hosted, multilingual municipal grievance platform combining tool-using AI agents, retrieval-augmented generation, human-supervised resolution and an authenticated MCP interface.

### Short application answer

Nivaran AI helps citizens report civic issues in English, Hindi and Marathi through a conversational interface. AI-assisted intake collects missing information, validates municipal categories and prepares a grievance for explicit citizen approval. Background services retrieve relevant historical cases, group related incidents and apply routing policies. Officers manage field work, while citizens track progress and confirm or dispute resolution. An OAuth-protected MCP server exposes citizen workflows to compatible AI clients.

### Detailed application answer

Nivaran AI is an end-to-end municipal grievance management project for Nanded. It combines a Flutter citizen application, a React/TypeScript officer console, Python/FastAPI services and PostgreSQL with pgvector. A goal-driven intake agent uses constrained tools to search the category catalog, resolve location, update a draft, request optional evidence and prepare a confirmation card. A separate LangGraph intake implementation provides structured parsing, policy enforcement, clarification and audit stages.

After explicit submission, an asynchronous AWS SQS pipeline enriches the grievance using tiered vector and lexical retrieval, associates related reports with incidents, and applies deterministic policy checks to select human review or an eligible AI workflow. Resolution services coordinate work orders, officer action, SLA monitoring, citizen feedback and audit records. Sensitive or uncertain cases require human oversight. The project also includes verified-account email notifications through Brevo and an OAuth-protected MCP server for citizen intake, tracking and feedback through compatible AI clients. The application is deployed on AWS using S3, CloudFront, EC2, RDS and Docker, with Terraform configuration and automated test suites.

## Resume-ready version

**Nivaran AI | Agentic Municipal Grievance Management**  
Python, FastAPI, LangGraph, Flutter/Dart, React, TypeScript, PostgreSQL, pgvector, Redis, AWS, Docker, Terraform, MCP

Select three or four bullets matching your own contribution:

- Developed a multilingual citizen grievance workflow with conversational intake, location and photo evidence, editable draft review, anonymous filing, receipt tracking and citizen resolution feedback.
- Implemented catalog-grounded AI intake and tiered RAG over historical grievances using PostgreSQL/pgvector, with deterministic policy gates and human escalation for sensitive, uncertain or unsupported cases.
- Built an OAuth-protected MCP interface exposing citizen drafting, explicit-confirmation registration, private status lookup and resolution feedback to compatible AI clients.
- Integrated asynchronous grievance processing, incident grouping, SLA monitoring, officer work-order workflows and auditable status notifications across Python services.
- Deployed the citizen application on AWS S3/CloudFront and backend services through Docker/EC2, with relational persistence, infrastructure configuration and automated verification.
- Refined responsive citizen UX with accessible before/after controls, viewport-based image loading, reduced-motion skeleton placeholders and tested tracking and draft-edit actions.

Do not add a percentage improvement, user count, accuracy score or claim of sole ownership without supporting evidence.

## End-to-end citizen and officer workflow

1. A citizen opens the portal and chooses sign-in or anonymous filing. Signed-in users can maintain account-linked case history; anonymous users retain a private receipt.
2. The citizen types or uses supported speech input in English, Hindi or Marathi. Speech handling supports transient transcription rather than storing raw recordings as grievance data.
3. Intake distinguishes new reports, corrections, status inquiries, feedback and out-of-scope messages.
4. The agent extracts the issue and location, searches the controlled catalog, and requests missing information. Location can be supplied as an address/landmark or GPS. Optional photos can be attached through the citizen app.
5. The citizen reviews the structured draft. “Edit Details” sends corrections to the same draft. A correction does not automatically submit the complaint.
6. Explicit confirmation creates the grievance and returns its real grievance ID and receipt. Retry/idempotency controls reduce duplicate submissions.
7. An asynchronous enrichment worker retrieves eligible precedents and groups related incidents while retaining each citizen’s individual grievance identity.
8. Rules determine routing eligibility. A recommended department is distinct from an authorized assignment; new central-review cases do not automatically grant department access.
9. A Resolving Officer can review, assign, dispatch, correct or escalate the case. Department officers perform authorized field work and report evidence/completion.
10. Resolution services coordinate the allowed next action, task state, notification and audit trail. AI cannot physically repair a road or verify field work merely by generating text.
11. The citizen tracks stages and responds to the reported resolution. Disputes/reopening return to human oversight; protected categories cannot be autonomously closed.
12. SLA services identify risk or overdue cases and create deduplicated warning/escalation records. Verified account-linked users are eligible for email updates; anonymous/confidential cases follow the applicable privacy rules.

## What makes it agentic

The system uses language models for interpretation, follow-up questions and constrained planning, with tools and policy checks controlling real state changes. It is more than a static question-answer chatbot.

### Intake agent tools

Implemented in `services/api/domain/intake_tools.py` and orchestrated by `services/api/domain/goal_agent.py`.

| Tool | Responsibility |
|---|---|
| `search_category_catalog` | Find valid civic categories from the reference catalog |
| `resolve_taluka` | Resolve a location against supported talukas |
| `update_draft` | Apply validated fields to the current draft |
| `lookup_citizen_ticket` | Look up a referenced ticket through the supported context |
| `prepare_confirmation_card` | Check readiness and return the current review card |
| `request_current_location` | Request a GPS/manual-location interaction |
| `request_supporting_images` | Request optional supporting photographs |

The goal-driven intake loop has a bounded tool-step budget. Language-model output does not authorize arbitrary database operations. Backend validation, catalog membership, ownership and privacy controls still apply.

### LangGraph intake implementation

`services/intake-agent/app/graph.py` defines:

`parse_and_evaluate → policy_gate → clarification_planner → audit_builder`

The project contains both this LangGraph implementation and the newer goal-driven tool loop. Do not describe every service as a LangGraph agent. PostgreSQL checkpointing is supported, with an in-memory fallback when configured persistence is unavailable.

### Resolution agent and solver

`packages/resolution/nivaran_resolution/agent.py` and `solver.py` implement constrained resolution planning and lifecycle handling. Named workflow steps include inspecting grievance context, consulting a department playbook, retrieving precedents, inspecting incident context, escalating to a human officer, creating an authorized work order, forwarding it and notifying the citizen.

Important solver functions include `solve`, `create_department_task`, `check_sla`, `notify_citizen`, `on_citizen_feedback` and `on_sla_breach`. Worker entry points include `resolve_grievance`, `complete_department_task`, `apply_citizen_feedback` and `sweep_sla`.

A real department-approved executor is a deployment/integration requirement. Recorded autonomous digital-action acceptance includes a deliberately scoped synthetic directory-correction executor. This does not establish general autonomous completion of real municipal work.

## RAG and incident intelligence

**Retrieval-Augmented Generation (RAG)** supplies relevant prior grievance and resolution evidence to downstream planning. It is not model fine-tuning.

The current enrichment implementation is in `services/enrichment-worker`, particularly `tiered_rag.py`, `incident_cluster.py` and `enrichment_pipeline.py`.

- PostgreSQL/pgvector stores and searches embedding representations.
- Retrieval first looks for matching category and taluka, then matching category and department, and can fall back to PostgreSQL trigram lexical similarity.
- Retrieval considers resolved/closed eligible records and excludes sensitive, identity-hiding or explicitly excluded precedents.
- It applies similarity/quality floors, avoids duplicate precedent IDs and repeated historical content, and normally returns up to five precedents.
- Context health distinguishes useful evidence, a novel case and degraded vector retrieval. Missing history is not presented as successful retrieval.
- Related complaints can be grouped under an incident without removing their separate grievance IDs, receipts or access rights.
- Gemini embedding support and deterministic mock embeddings are implemented behind configuration. The code’s default dimension is 1,536; do not claim a particular live provider/model configuration without checking that environment.
- Historical seed fixtures exist in the repository. The recorded fresh-start reset removed operational grievance history, so there is no basis to claim the current live site always has hundreds of available precedents.

## MCP integration

**Model Context Protocol (MCP)** exposes backend operations as discoverable typed tools for compatible AI clients. It does not replace the backend, create a second grievance database or give the language model administrator permissions.

Implementation: official Python MCP SDK/FastMCP, Streamable HTTP transport, Pydantic schemas, a citizen OAuth bridge, Redis-backed shared state/rate limiting and explicit confirmation controls.

Current `municipal-grievance-mcp/app/server.py` defines **nine tools**. Older README/testing text lists eight because it predates the feedback tool.

| Tool | Role |
|---|---|
| `classify_grievance` | Analyze the report and validate the returned catalog mapping; no registration |
| `get_departments` | Retrieve real departments and category mappings |
| `get_locations` | Retrieve the supported taluka directory |
| `get_wards` | Explicitly report that a verified ward API is unsupported |
| `prepare_grievance` | Create a backend draft |
| `reply_to_grievance` | Answer clarification questions or correct that draft |
| `create_grievance` | Register only after approval of the reviewed draft |
| `get_grievance_status` | Read status with account ownership or the anonymous receipt capability |
| `submit_grievance_feedback` | Submit the citizen’s explicit confirmation or dispute |

Security includes OAuth/PKCE, consent and redirect validation, scope checks, ownership validation, refresh rotation/revocation, rate limiting and signed confirmation tickets. Citizen tools do not expose officer administration or direct database access. Receipt and stream capabilities stay private.

The Gemini adapter translates discovered tool schemas into Gemini function declarations and requires a trusted UI confirmation signal for writes. ChatGPT connection guides and OAuth discovery support compatible account connections. The user reported that client setup was resolved; this summary did not independently re-certify logged-in ChatGPT/Gemini connections. Consumer-platform availability depends on account/workspace support.

## Client applications

**Citizen:** Flutter/Dart for web and Android; multilingual text/voice intake, sign-in/anonymous entry, optional photos, geolocation, draft review/correction, receipts, case history, stage tracking and feedback. Android is a supported target, not a claim of an app-store release.

**Officer/admin:** React 18, TypeScript, Vite and Tailwind-based console with case queues, central resolution/assignment, authorized department tasks, case actions, evidence, history and monitoring. SSE provides officer update events.

**Citizen landing improvements:** official-source municipal imagery, illustrative before/after sliders, reporting guidance, clear CTAs, mobile layouts, viewport-triggered lazy images, reserved image sizes, bounded shimmer/reduced-motion skeletons and a boot-time page skeleton. Generated comparison scenes are labeled illustrations, not records of real completed work.

## Technology and infrastructure map

| Area | Technologies and use |
|---|---|
| Citizen interface | Flutter, Dart, Provider, HTTP, browser geolocation/media integrations |
| Officer console | React, TypeScript, Vite, Tailwind, React Router, Recharts |
| API/contracts | Python, FastAPI, Pydantic, shared JSON/OpenAPI contracts |
| AI | Goal-driven tool calling, LangGraph intake graph, configurable DeepSeek/Gemini adapters and deterministic fallbacks |
| Retrieval/data | PostgreSQL 16, pgvector, trigram search, catalog tables, transaction-based workflow state |
| Async processing | AWS SQS/DLQ, enrichment/routing workers, transactional outbox, retries and deduplication |
| Runtime support | Redis, PgBouncer, Docker/Compose |
| Speech | Deepgram speech integration and transient STT/TTS endpoints; microphone/device behavior depends on environment |
| Notifications | Brevo transactional email for eligible verified accounts; outbox-driven delivery |
| Hosting | S3/CloudFront for frontend assets; Docker on EC2 for API/workers; RDS for relational persistence |
| Infrastructure/operations | Terraform, AWS CLI, GitHub Actions configuration, versioned frontend assets and CloudFront invalidation |
| Observability/testing | Audit records, optional Langfuse tracing, pytest, Flutter widget/controller/model tests, TypeScript/Vite build checks |

Model names and deployment defaults are configurable. Avoid presenting one hardcoded model version as the project’s permanent architecture.

## Security, privacy and reliability

- Deterministic PII redaction before model/trace exposure; catalog-driven masking for sensitive reports.
- Protected categories require human oversight; disputes and unsupported actions must not be auto-closed.
- Stream/receipt capabilities are stored as hashes in the grievance backend; raw capabilities must not appear in public URLs, logs or email.
- Citizen ownership and role/department scopes protect case access, attachments and officer actions.
- Explicit confirmation is required before complaint registration and citizen feedback writes.
- Idempotent message/draft handling, transactional assignment, outbox processing and audit trails support traceability and retries.
- Failed database writes must not acknowledge SQS messages; failed work can be retried or isolated through DLQs.
- Email is restricted by verification/privacy rules, with provider errors redacted. Provider acceptance is not proof of inbox delivery.
- Raw speech audio is not retained as grievance storage; speech transcription may be proxied transiently.

## Useful code and script map

| Path | Purpose |
|---|---|
| `services/api/domain/goal_agent.py` | Goal-driven intake orchestration |
| `services/api/domain/intake_tools.py` | Validated intake tool functions |
| `services/intake-agent/app/graph.py` | LangGraph intake stages/checkpoint integration |
| `services/enrichment-worker/worker.py` | SQS enrichment entry point |
| `services/enrichment-worker/tiered_rag.py` | Tiered precedent retrieval |
| `services/routing-worker/worker.py` | Consume route-ready events and enforce assignment policy |
| `services/resolution-worker/worker.py` | Resolution/feedback/SLA entry points |
| `services/sla-watchdog/worker.py` | At-risk and overdue scanning |
| `services/outbox-dispatcher/worker.py` | Dispatch recorded events/notifications |
| `services/reembed-worker/worker.py` | Embedding maintenance |
| `services/workers/citizen_email.py` | Brevo status-message composition and delivery |
| `municipal-grievance-mcp/app/server.py` | MCP tool definitions and OAuth wiring |
| `municipal-grievance-mcp/app/gemini_adapter.py` | Gemini function-declaration bridge |
| `scripts/deploy_frontend.sh`, `scripts/deploy_frontend.py` | Citizen/admin publishing helpers |
| `infra/docker/deploy.sh` | Backend runtime deployment helper |
| `scripts/test_central_workflow.py` | Central assignment/resolution scenario checks |
| `scripts/test_hackathon_workflow.py` | Synthetic authorized executor/SLA/protected-case acceptance |
| `scripts/e2e_mcp_resolution.py` | MCP-to-resolution scenario verification |
| `scripts/publish_hackathon_traces.py` | Publish allowlisted synthetic evidence traces |
| `scripts/prod_live_suite.py`, `scripts/stress_validation.py` | Operational verification helpers; inspect scope before running |

`services/workers` contains legacy/pure helpers; the production compose configuration uses `services/enrichment-worker` for Component 2. Never execute reset, seed or stress scripts merely to populate a job application.

## Evidence and claim limits

**Directly verified in the latest website work:** 29 Flutter tests passed, Flutter analyzer clean, release build succeeded, website deployed, live mobile/desktop tracking navigation and startup-skeleton lifecycle checked. Earlier live checks also verified touch/keyboard comparison controls and deferred image requests.

**Recorded earlier backend/MCP evidence:** `municipal-grievance-mcp/TESTING_REPORT.md` records 546 Python tests passed and 9 skipped, OAuth/MCP checks and isolated backend integration. This is historical test evidence, not a fresh full-repository result from this summary task. Older documents contain smaller/earlier counts and stale infrastructure limitations.

**Reference catalog:** the recorded configuration contains 30 categories, 20 departments and 16 talukas. These are catalog sizes, not numbers of active government partners or citizens served.

**Telegram:** the user reports an existing bot. No bot implementation or verified public bot URL was found in this source snapshot. Mention it only as a user-reported additional channel; do not claim personally implementing or independently testing it without evidence.

**WhatsApp:** adapter scaffolding exists; it is documented as deferred. Do not list it as a completed production integration.

**Other limits:** no verified adoption/revenue/latency/accuracy improvement, no proof of government endorsement, no blanket autonomous physical resolution, no independently confirmed email inbox delivery, no verified ward directory, and no MCP photo-ingestion implementation in this version. Do not convert illustrative photos or synthetic acceptance cases into real-world impact statistics.

## Interview preparation

**Why is this agentic?** The intake loop chooses constrained tools and follow-up actions toward a complete reviewable grievance. Resolution planning consults evidence and playbooks, while deterministic gates authorize or reject state changes.

**Where is RAG used?** After intake, the enrichment pipeline retrieves relevant eligible resolved complaints and their outcomes. Evidence informs downstream planning; it does not establish that the new issue has already been fixed.

**Why deterministic routing around an LLM?** Sensitive-category, ownership, assignment and authorization rules need consistent enforcement. A model can propose an interpretation; it cannot bypass policy or grant itself permissions.

**How are duplicate complaints handled?** Related reports can share an incident context, while each keeps its own ID, receipt and feedback path.

**What does resolution mean?** Authorized assessment/action, department work/evidence and citizen response. Dispatching a work order is not proof of completion. A dispute returns the case to human oversight.

**Why MCP?** It exposes reusable typed citizen operations to compatible AI clients through the same validated backend, rather than building a separate grievance system for each assistant.

**How is failure handled?** Bounded agent loops, typed validation, model fallbacks, context-health flags, human escalation, queue retry/DLQ handling and auditable outbox processing. No fabricated success on provider failure.

**What would you improve next?** Broader approved department executors, independent client-connection acceptance tests, notification-delivery/bounce visibility, formal load/accessibility testing, grounded evaluation datasets and measured routing/retrieval quality.

## Instructions for an employment-form agent

Use the short or detailed description according to the field’s length. Keep this as a personal project entry unless the user supplies an employer, internship or official client relationship. Do not infer job title, dates, team size, awards, ownership, degree, employment duration or business metrics. Describe only contributions the applicant confirms. Prefer “implemented MCP-compatible citizen workflows” to an unverified claim of universal ChatGPT/Gemini availability. Distinguish current code, recorded tests, user-reported integrations and future work. Never submit secrets, account credentials, private infrastructure identifiers or citizen data.
