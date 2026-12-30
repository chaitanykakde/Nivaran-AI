# Docs

Operating notes and design records for Nivaran AI Part 1.

| Document | Contents |
| --- | --- |
| [architecture/part1-overview.md](architecture/part1-overview.md) | System shape, channels, and data flow |
| [local-development.md](local-development.md) | Local Compose setup and helper scripts |
| [aws-bootstrap.md](aws-bootstrap.md) | Low-credit AWS bootstrap runbook |
| [aws-rds.md](aws-rds.md) | Dev RDS Postgres, secret retrieval, and S3 seed |
| [security-and-privacy.md](security-and-privacy.md) | Audio, token, PII, and secret rules |
| [api/README.md](api/README.md) | Planned HTTP surface |
| [adr/0001-part1-web-app-first.md](adr/0001-part1-web-app-first.md) | Web/App-first decision |
| [adr/0002-low-credit-aws-bootstrap.md](adr/0002-low-credit-aws-bootstrap.md) | Bootstrap footprint decision |
| [ops-runtime-limits.md](ops-runtime-limits.md) | Live t3.micro / single-AZ RDS limits and alarm guardrails |
| [CLOUD_WORKFLOW_VERIFICATION.md](CLOUD_WORKFLOW_VERIFICATION.md) | Cloud policy/agent checks, actual open-case audit, measured timings, remaining gaps and speed improvements |
| [CURRENT_SYSTEM_WORKFLOW.md](CURRENT_SYSTEM_WORKFLOW.md) | Current policy-aware architecture, officer hierarchy, notice answers, Judge approval and public portals |
| [SLA_SPEED_RELEASE.md](SLA_SPEED_RELEASE.md) | SLA inbox fixes, agent latency budgets and available cloud rollout |
| [SOURCE_CHANNELS_AND_PUBLIC_UI.md](SOURCE_CHANNELS_AND_PUBLIC_UI.md) | Automatic source tags, reply defaults, public search, themed editor and adapter activation |

Keep architecture PDFs in `architecture/` when they exist. New decisions go in `adr/` with the next unused number.

Current outstanding work: [REMAINING_TASKS.md](REMAINING_TASKS.md).

Admin screen audit and design changes: [ADMIN_UI_AUDIT.md](ADMIN_UI_AUDIT.md).
