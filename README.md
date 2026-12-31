# Nivaran AI

**A multilingual municipal grievance platform for citizens, resolving officers, and department teams.** Residents can file and track a case by chat or voice. Officers get the evidence, policy decision, and work history they need to resolve it.

[Citizen portal](https://dq8boqvd8dkmu.cloudfront.net/) · [Officer console](https://d397u3xd8kh7nq.cloudfront.net/) · [Public HackFusion evidence](https://d397u3xd8kh7nq.cloudfront.net/hackfusion-judge.html) · [Municipal MCP](municipal-grievance-mcp/README.md)

[See the workflow](#how-a-case-moves) · [Explore use cases](#use-cases) · [Run locally](#run-locally) · [Find technical docs](#documentation)

## The product at a glance

| Citizen portal | Public judge dashboard |
| :--- | :--- |
| [![Nivaran citizen landing page with grievance filing and tracking entry points](docs/assets/citizen-portal.jpg)](https://dq8boqvd8dkmu.cloudfront.net/) | [![HackFusion evidence page showing the case workflow and the five-field AI action audit](docs/assets/judge-dashboard.jpg)](https://d397u3xd8kh7nq.cloudfront.net/hackfusion-judge.html) |
| Current Flutter build preview. File by chat or voice, review the draft, and follow the case. | See the decision, verified action, and original audit for a synthetic case. Opens without signing in. |

| Who | What they can do |
| --- | --- |
| **Citizen** | File in Marathi, Hindi, or English. Sign in to see case history or file anonymously and keep the private receipt. Confirm or dispute the outcome. |
| **Resolving Officer** | Review cases requiring human handling, inspect AI decisions, correct or reopen eligible cases, and formally assign work. |
| **Department Officer** | Receive assigned work orders, update progress, and submit a completion note or proof when required. |
| **Super Admin** | Review workload, incidents, audit history, and SLA risks across departments. |

## How a case moves

```mermaid
flowchart LR
    Citizen["Citizen<br/>Chat or voice"] --> Intake["1 · Intake agent<br/>Clarify and confirm draft"]
    Intake --> Evidence["2 · Enrichment<br/>Retrieve precedents and group incidents"]
    Evidence --> Router["3 · Rules router<br/>Apply policy and pick a lane"]
    Router -->|"Approved digital action"| AI["4 · AI resolver<br/>Execute and verify"]
    Router -->|"Human action required"| Officer["4 · Resolving Officer<br/>Review and authorize"]
    AI -->|"Action unavailable or unverified"| Officer
    Officer -->|"Work order issued"| Department["Department<br/>Complete work and attach proof"]
    AI -->|"Verified"| Review["Citizen reviews outcome"]
    Department --> Review
    Review -->|"Confirm"| Closed["Case closed"]
    Review -->|"Dispute"| Officer

    classDef agent fill:#e0f3e9,stroke:#217253,color:#15352b
    classDef decision fill:#faf0d9,stroke:#a87922,color:#3a2c14
    class Intake,AI agent
    class Router,Officer decision
```

**Two agents handle distinct jobs.** Intake turns a messy complaint into a draft and asks for missing details. Resolution runs an approved action and checks its result. Between them, enrichment retrieves evidence and the rules router applies the Category Master. Department officers gain access once a resolving officer formally assigns the case.

## Use cases

| Situation | How Nivaran handles it | Evidence |
| --- | --- | --- |
| **An unclear location** | Intake asks for a named landmark or location pin before offering the draft for confirmation. | [Intake and failure scenarios](docs/COMPONENT_WORKFLOW_PLAN.md#review-scenarios) |
| **Several reports describe the same incident** | Semantic similarity and location and time checks help group related reports. Each citizen keeps a separate tracking ID. | [Live synthetic case and retrieval trace](https://us.cloud.langfuse.com/project/cmy4lgxg8002oad0eawlhkpfz/traces/f312ff8d0fd1cdabd75546a560c7a074) |
| **A grievance needs field work** | Central review authorizes the work order. The department records completion, then the citizen can confirm or dispute. | [Department handoff smoke test](scripts/test_central_workflow.py) |
| **A report is sensitive** | Policy sends it to authorized human review. The synthetic example produced no department work order. | [Public synthetic human-review evidence](https://us.cloud.langfuse.com/project/cmy4lgxg8002oad0eawlhkpfz/traces/85892396161a35d58a0cdb83bb755c68) |
| **An open case is approaching its deadline** | The watchdog can flag it before breach using comparable historical durations or time remaining, and the officer console shows an at-risk filter. | [Public synthetic SLA evidence](https://us.cloud.langfuse.com/project/cmy4lgxg8002oad0eawlhkpfz/traces/de5d9447165dd5dfee181903ad2b085b) |
| **An approved digital correction can be automated** | The synthetic executor updates a mock directory entry, reads it back, and requests citizen confirmation after verification. | [Original five-field backend audit](https://us.cloud.langfuse.com/project/cmy4lgxg8002oad0eawlhkpfz/traces/f312ff8d0fd1cdabd75546a560c7a074?observation=f8a9e0bdc90a7f99&mobileTab=info) |

## Features and controls

- **Conversational intake.** The Flutter client supports text and Deepgram speech where configured. Citizens can review a structured draft before they file.
- **Private tracking.** Signed-in citizens have a case history. Anonymous citizens use a private receipt for authorized actions and tracking through supported integrations.
- **Human oversight.** Sensitive or uncertain cases go to authorized reviewers. Department access follows assignment. Case history distinguishes AI actions from officer actions.
- **Traceable decisions.** The officer timeline and Langfuse show the `AI_SYSTEM` audit fields: actor, model or executor, confidence, UTC timestamp, and a decision explanation. Unavailable confidence is recorded as `null`. Public judge links use synthetic cases.
- **Connected intake.** The [Municipal MCP](municipal-grievance-mcp/README.md) reuses the citizen API for supported clients. See the [ChatGPT guide](municipal-grievance-mcp/CHATGPT_INTEGRATION_GUIDE.md) and [Gemini developer guide](municipal-grievance-mcp/GEMINI_INTEGRATION_GUIDE.md) for their respective setup flows.
- **Citizen notifications.** Resolution status is available in the portal. [Email delivery](docs/CITIZEN_NOTIFICATION_AND_ACCESS.md) depends on server-side provider configuration and citizen email verification.

The verified automated action is a **synthetic directory correction**. Field work requires a department, and real digital actions require a department-approved integration.

## Repository map

| Area | Stack and responsibility |
| --- | --- |
| [Citizen app](apps/mobile/) | Flutter client for intake, sign-in, and tracking |
| [Officer console](apps/admin/) | React and TypeScript workspace for triage, assignment, and oversight |
| [API and workers](services/) | FastAPI, intake agent, enrichment, routing, resolution, SLA watchdog, and outbox |
| [Shared packages](packages/) | Contracts, policy catalog, resolution tools, and database migrations |
| [Municipal MCP](municipal-grievance-mcp/) | Citizen-facing tool adapter and OAuth bridge |
| [Infrastructure](infra/) | Docker and AWS deployment configuration. PostgreSQL with pgvector, SQS, S3, and CloudFront |

## Run locally

The [local development guide](docs/local-development.md) covers environment variables, Compose, and ports. For the client surfaces, point each app at a running FastAPI instance, for example `http://localhost:8000`.

```bash
# Officer console
cd apps/admin
npm ci
VITE_API_BASE=http://localhost:8000 npm run dev
```

```bash
# Citizen portal
cd apps/mobile
flutter pub get
flutter run -d chrome --dart-define=NIVARAN_API_BASE=http://localhost:8000
```

Use `flutter test` in `apps/mobile` and `npm run build` in `apps/admin`. The [backend CI workflow](.github/workflows/ci-backend.yml) shows how to install the test dependencies. The [central workflow smoke test](scripts/test_central_workflow.py) and [HackFusion workflow test](scripts/test_hackathon_workflow.py) create synthetic cases in the environment where they run.

## Documentation

| I want to… | Start here |
| --- | --- |
| See what changed in the latest release | [December 30–31 release notes](docs/README-2026-12-30-31.md) |
| Understand the full case lifecycle and role boundaries | [Component workflow and review scenarios](docs/COMPONENT_WORKFLOW_PLAN.md) |
| Understand the officer portal and assignment model | [Officer console architecture](docs/ADMIN_DASHBOARD_ARCHITECTURE.md) |
| Integrate with the system | [API integration](docs/API_INTEGRATION.md) · [Intake API notes](docs/api/README.md) |
| Deploy or operate it | [AWS bootstrap](docs/aws-bootstrap.md) · [RDS setup](docs/aws-rds.md) · [Runtime limits](docs/ops-runtime-limits.md) · [GitHub workflows](docs/github-workflows.md) |
| Review privacy and citizen access | [Security and privacy](docs/security-and-privacy.md) · [Citizen notifications and access](docs/CITIZEN_NOTIFICATION_AND_ACCESS.md) |
| Prepare or reproduce the demo | [Public judge dashboard](https://d397u3xd8kh7nq.cloudfront.net/hackfusion-judge.html) · [HackFusion verification](docs/COMPONENT_WORKFLOW_PLAN.md#hackathon-verification) |
