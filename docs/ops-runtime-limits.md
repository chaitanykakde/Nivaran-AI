# Live runtime limits (dev EC2 / RDS)

This stack is production-shaped, not highly available. These are the current host limits.

## Compute and database

- EC2 `i-055611921a41c2d79` is `t3.micro` (~913 MiB RAM, 2 vCPU). Redis + PgBouncer + API + workers need the 2 GiB swapfile created by `infra/docker/deploy.sh`.
- RDS `nivaran-ai-dev-pg` is `db.t4g.micro`, single-AZ, and publicly reachable. There is no Multi-AZ failover.
- Apps connect through PgBouncer in transaction mode (`prepare_threshold=None`). Super Admin reads use the `nivaran_readonly` role directly against RDS.

## Guardrails that must stay verified

- CloudWatch alarms: `nivaran-grievance-dlq-depth`, `nivaran-route-ready-dlq-depth`, `nivaran-rds-connections`, `nivaran-worker-lag-submitted`, `nivaran-worker-lag-route-ready`.
- Super Admin `POST` / `PATCH` / `DELETE` on `/api/officer/analytics` returns `405`.
- Officer HTML remains at CloudFront `/officer.html` and `/superadmin.html`. Flutter Web/Android artifacts are not published while the Flutter SDK is absent from the build host.

## Clustering / RAG notes

- Neural attach threshold is cosine `0.81`. Measured Gemini near-miss for unrelated Nanded water text was `0.7934` and must not attach.
- RAG precedents are `RESOLVED` only, and exclude `sensitive` / `identity_hiding` rows.
- Citizen `DISPUTE` keeps canonical status `DISPUTED` (schema also accepts `REOPENED`) and always returns the ticket to the owning department `HUMAN_QUEUE`.
