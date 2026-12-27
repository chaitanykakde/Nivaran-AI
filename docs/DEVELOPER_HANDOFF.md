# Nivaran AI developer handoff

## Start here

Nivaran accepts civic grievances from citizens, groups them into incidents,
routes work to the relevant departments, verifies completion evidence, and
asks the citizen to confirm or dispute resolution.

| Surface | URL |
| --- | --- |
| Citizen intake and private tracking | [Citizen portal](https://dq8boqvd8dkmu.cloudfront.net/) |
| Addressal Officer | [Central queue](https://d397u3xd8kh7nq.cloudfront.net/addressal/queue) |
| Department Resolver Officer | [Work-order inbox](https://d397u3xd8kh7nq.cloudfront.net/resolver/work-orders) |
| Super Admin | [Officer sign-in](https://d397u3xd8kh7nq.cloudfront.net/) |
| Public transparency | [Public AI logs](https://d397u3xd8kh7nq.cloudfront.net/public/ai-logs) |

The public logs require no account. The hosted officer console uses provisioned
accounts. Keep shared test passwords in local or isolated fixture environments.
See [local development](local-development.md) for fixture accounts and setup.

## How the workflow fits together

1. Flutter citizen intake in `apps/mobile` calls the FastAPI intake routes.
   The intake agent collects missing details before filing. Anonymous citizens
   track and acknowledge cases with private receipts.
2. The enrichment worker scrubs text, embeds it, matches an incident, retrieves
   resolved precedents, and calculates recurrence and workload indicators.
3. The routing worker checks locks for the whole incident before enqueueing the
   Planner. Protected and disputed cases receive human handling.
4. The Planner proposes work. Deterministic tools validate routing and create
   single-department or D020 joint work orders with a verification brief.
5. The SLA watchdog independently records deduplicated department alerts and
   escalates critical deadlines.
6. Departments upload after-repair proof and submit work. The Judge checks
   freshness and duplicate hashes before considering evidence against that
   department's checklist. Addressal approves closure during the current
   rollout. Citizens can confirm or reopen a case.

## Code map

| Area | Entry points |
| --- | --- |
| API and authentication | `services/api/main.py`, `services/api/guards/officer_auth.py` |
| Intake agent | `services/api/domain/goal_agent.py`, `services/api/domain/draft_service.py` |
| Shared contracts | `packages/contracts/nivaran_contracts/` |
| Planner and Judge | `agents/planner/`, `agents/judge/`, `services/planner-worker/`, `services/judge-worker/` |
| Deterministic actions | `services/tools/`, `services/api/domain/incident_desk.py` |
| Officer app | `apps/admin/src/pages/IncidentDesks.tsx`, `incident-desks.css`, `Login.tsx` |
| Public logs | `services/api/routers/public_ai_logs.py`, `apps/admin/src/pages/PublicAILogs.tsx` |
| Database | `packages/seed-data/sql/97-incident-officer-desks.sql` through `98a-agent-verification.sql` |

The officer redesign shares a light theme across both roles, with aligned status
and deadline columns, secondary details on demand, and focused workspaces.
Agent audit rows attach to the grievance, intake draft, or incident. Public
explanations are selected from approved wording. Protected case content and
private evidence stay in authorized workflows.

## Running and releasing

Use local PostgreSQL with pgvector and local file storage. Apply migrations
in place. Set `NIVARAN_INCIDENT_DESKS=1` and `NIVARAN_AGENT_WORKFLOW=1`
for the new workflow. DeepSeek serves planning and text judging. Configure an
approved image-capable model for photo verification. Hosted admin builds use
the cloud API URL and `VITE_INCIDENT_DESKS=true`.

Run `pytest`, the admin TypeScript and production build, and
`scripts/run_e2e_benchmark.py` against the isolated fixture setup.
`scripts/check_incident_readiness.py` checks the backend, database schema,
and worker backlog. See the [verification report](agent-workflow-verification.md)
for results and limits.

## Open verification

The local joint workflow and the staged manual approval/acknowledgement path
passed. A separate staging explanation check confirmed model-selected Planner
and Judge explanations. Fresh Intake explanation capture still needs a complete
hosted verification. Government readiness also depends on approved external
evidence processing and sustained write and upload capacity.
