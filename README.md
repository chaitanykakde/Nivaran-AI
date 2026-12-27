# Nivaran AI

Nivaran AI is a grievance-intake platform. **Part 1** is Web/App-first: citizens file a grievance from the Flutter intake app (`apps/mobile`, also served as the CloudFront web UI), the backend runs a short clarification loop, and the system stores transcript plus metadata. WhatsApp is reserved as a later channel.

This repository is a monorepo. Business logic is still thin: the folder layout, local stack, shared contracts, and low-credit AWS bootstrap are in place so later work can land in the right place.

**Repository:** [https://github.com/chaitanykakde/Nivaran-AI](https://github.com/chaitanykakde/Nivaran-AI)

## What Part 1 includes

| Area | Status |
| --- | --- |
| Monorepo layout (`apps/`, `services/`, `packages/`, `infra/`) | Ready |
| Local Docker stack (Postgres 16 + pgvector, API placeholder, worker placeholder) | Ready |
| AWS bootstrap (S3 media bucket, SQS `grievance-submitted`, SQS `grievance-dlq`) | Applied in `nivaran-dev` |
| Dev RDS Postgres 16 + pgvector, schema, and S3 seed | Applied in `nivaran-dev` |
| FastAPI intake endpoints, LangGraph agent, Flutter citizen intake | Live on CloudFront |
| WhatsApp adapter | Parked for Part 2+ |

## Repository layout

```
Nivaran-AI/
├── apps/
│   └── mobile/                  # Flutter citizen intake (web + Android)
├── services/
│   ├── api/                     # FastAPI intake API
│   ├── intake-agent/            # LangGraph intake agent
│   ├── workers/                 # SQS consumers and DLQ replay
│   └── adapters/whatsapp/       # Parked Part 2+ channel hook
├── packages/
│   ├── contracts/               # OpenAPI/JSON schemas and enums
│   └── seed-data/               # CSVs, loader specs, SQL
├── infra/terraform/
│   ├── bootstrap/               # Low-credit S3 + SQS/DLQ
│   ├── envs/dev/                # Dev environment wiring
│   └── modules/                 # part1_core, compute_ec2
├── scripts/                     # Local helpers
├── docs/                        # Architecture, ADRs, runbooks
├── docker-compose.yml
├── .env.example
└── README.md
```

| Path | Role |
| --- | --- |
| `apps/` | Client surfaces only |
| `services/` | Backend, agents, workers, adapters |
| `packages/` | Shared schemas and seed data |
| `infra/` | AWS Terraform |
| `docs/` | Architecture, decisions, and operating notes |

## Part 1 rules

1. **Do not store raw Web/App audio.** Speech-to-text runs on the client (Deepgram or on-device). The server receives transcript and metadata.
2. **Store `stream_token` and `receipt_token` only as SHA-256 hashes.** Raw tokens are issued once to the client and never written to the database.
3. **Keep WhatsApp off the Part 1 critical path.** `services/adapters/whatsapp/` is a forward-compatible hook. Server-side STT for WhatsApp is deferred.
4. **Keep AWS cheap.** Bootstrap creates no NAT Gateway, RDS, ECS, or EC2. Apply is manual.

## Quick start (local)

Requirements: Docker Desktop, and optionally Terraform >= 1.6 plus the AWS CLI.

```bash
cp .env.example .env
docker compose up --build
```

| Service | URL |
| --- | --- |
| API health | [http://localhost:8000/health](http://localhost:8000/health) |
| Postgres | `localhost:5433` (host port; container still uses 5432) |

Host port `5433` is the default so Compose does not collide with a local Postgres already bound to `5432`.

Helper scripts:

```bash
./scripts/compose_up.sh
./scripts/test_token_hash.sh
./scripts/seed_db.sh
```

More detail: [docs/local-development.md](docs/local-development.md).

## AWS bootstrap

The bootstrap stack creates:

- one private S3 bucket for optional draft/grievance media
- SQS queue `grievance-submitted`
- SQS dead-letter queue `grievance-dlq`

```bash
cd infra/terraform/bootstrap
export AWS_PROFILE=nivaran-dev
export AWS_DEFAULT_REGION=ap-south-1

terraform init
terraform fmt
terraform validate
terraform plan -out=tfplan
# Apply only after you review the plan:
terraform apply tfplan
terraform output
```

Do not commit `.env`, `*.tfvars`, `*.tfstate*`, `tfplan`, or `.terraform/`.

Full runbook: [docs/aws-bootstrap.md](docs/aws-bootstrap.md) and [infra/terraform/bootstrap/README.md](infra/terraform/bootstrap/README.md).

Dev RDS, secret retrieval, and S3 seed: [docs/aws-rds.md](docs/aws-rds.md).

## Documentation

| Document | Contents |
| --- | --- |
| [docs/architecture/part1-overview.md](docs/architecture/part1-overview.md) | Part 1 system shape and data flow |
| [docs/local-development.md](docs/local-development.md) | Local setup, ports, and Compose |
| [docs/aws-bootstrap.md](docs/aws-bootstrap.md) | AWS profile, plan, apply, verify, destroy |
| [docs/aws-rds.md](docs/aws-rds.md) | Dev RDS, secret retrieval, and S3 seed |
| [docs/security-and-privacy.md](docs/security-and-privacy.md) | Audio, tokens, PII, and secrets |
| [docs/api/README.md](docs/api/README.md) | Planned Part 1 API surface |
| [docs/adr/0001-part1-web-app-first.md](docs/adr/0001-part1-web-app-first.md) | Why Part 1 is Web/App-first |
| [docs/adr/0002-low-credit-aws-bootstrap.md](docs/adr/0002-low-credit-aws-bootstrap.md) | Why bootstrap stays small |

## CI

| Workflow | Purpose |
| --- | --- |
| `.github/workflows/ci-backend.yml` | Backend and package checks |
| `.github/workflows/ci-clients.yml` | Web and mobile checks |
| `.github/workflows/terraform-plan.yml` | Terraform fmt/validate; apply stays manual |

WhatsApp adapter changes must not be required for Part 1 CI to pass.

## Current limitations

- API, worker, web, and mobile apps are placeholders.
- Intake endpoints, token guards, and the LangGraph loop are not implemented yet.
- Dev RDS is public and CIDR-scoped; there is no NAT Gateway or bastion.
- EC2 remains optional and off. NAT stays out of the low-credit stack.

## Municipal MCP integration

The independent [municipal-grievance-mcp](municipal-grievance-mcp/README.md) service reuses the existing citizen REST APIs and account authentication. See its [workflow audit](municipal-grievance-mcp/WORKFLOW_AUDIT.md), [testing report](municipal-grievance-mcp/TESTING_REPORT.md), and separate ChatGPT/Gemini connection guides. Fresh-start deployments must set `SEED_INCLUDE_HISTORY=0`. Status email uses server-side Brevo configuration and verified citizen email addresses.
