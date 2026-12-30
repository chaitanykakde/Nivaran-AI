# Remaining tasks after the policy, SLA and interface updates

This list separates completed software from work that still requires an adapter
handover, real citizens/officers, credentials or broader production acceptance.

| Task | Current state | Next action |
| --- | --- | --- |
| SLA backlog | Completed: 35 obsolete events have explicit superseded receipts; current reminders deliver to scoped inboxes | Monitor new failures; do not send outdated reminders |
| Agent timeout fixes | Deployed: shared budgets, pooled connections, earlier lookup suggestions and safe fallback | Continue latency monitoring; do not claim that external AI can never time out |
| Current backend/workers | API 00adf4f and notice-aware workers 5c4ad3d serving; exact-image policy/workflow gates passed; private voice bridge b19dba9 verified | Keep rollback images and record the new origin ports in future deployment tooling |
| Admin/citizen UI updates | Admin route/role audit completed at 1440/390; 74 after snapshots; citizen landing/intake hierarchy simplified with multilingual layout checks | Refresh open tabs; extend coverage when new conditional screens are introduced |
| MCP adapter | Updated candidate serves public CloudFront route; real service-to-API draft check stored MCP correctly | Exercise a citizen's authorized OAuth connection after rollout; synthetic service check did not cover interactive login |
| Email/Telegram activation | Updated source files deployed; running polling processes deliberately preserved their current sessions | Controlled handover that preserves drafts, pending updates and duplicate protection; verify on authorized mailbox/bot test accounts |
| Official-notice activation | API and live collector enabled; public upload → manual review → Addressal rejection verified; old QA notices expired; no queued runs | Register and verify genuine official feeds before enabling department publication or automatic notice answers. All official sources remain disabled; central manual-review uploads work. |
| Voice adapter activation | Deployed bridge b19dba9: old call relayed after cutoff, new real-model draft stored VOICE, repeated tool returned one draft | Complete an authorized inbound/audio conversation pilot; predecessor retained through the old-call lifetime. No outbound phone call was placed by deployment. |
| Missing policy answers | Latest read-only audit: 60 open grievances still need information | Citizens provide missing details through the existing follow-up flow |
| Overdue field work | Latest read-only audit: 28 service deadlines overdue | Duty/Supervisor/Senior/Addressal officers investigate and complete the actual work |
| Citizen email event | One obsolete event is FAILED; its stored status no longer matches the grievance and the address is unverified | Do not send the stale event; verify account ownership and test a fresh eligible update with an authorized recipient |
| Wider AI quality | Latest synthetic cloud batch: 20 actual model calls succeeded; this is not an accuracy percentage | Labeled multilingual/paraphrase/ambiguous-location/expired-notice/evidence-negative evaluation and human review |
| Load, monitoring and recovery | Sampled availability recorded; one connection failure in the second sample, successful follow-up reads | Bounded four-concurrent public read rerun passed: 424 requests, zero failures after quota fix. Still need sustained full workflow load, alerts and recovery exercise against agreed service targets |
| Government launch approval | Not established by these tests | Approved access ownership, retention, infrastructure hardening, recovery and operational sign-off |

Current actual-case audit: **61 open cases, zero current-rule mismatches, 84
valid department/level owner mappings**. The additional case appeared during the
session; acceptance tests themselves did not confirm/file live complaints.
Never invent missing answers or mark actual work complete to make acceptance green.

## Links

- [Citizen intake](https://dq8boqvd8dkmu.cloudfront.net/report)
- [Officer portal](https://d397u3xd8kh7nq.cloudfront.net)
- [Public workflow graph](https://d397u3xd8kh7nq.cloudfront.net/public/telemetry)
- [Public AI logs](https://d397u3xd8kh7nq.cloudfront.net/public/ai-logs)
- [Current architecture and responsibilities](CURRENT_SYSTEM_WORKFLOW.md)
- [Measured cloud verification](CLOUD_WORKFLOW_VERIFICATION.md)
- [SLA/speed release](SLA_SPEED_RELEASE.md)
- [Source channels and adapter limits](SOURCE_CHANNELS_AND_PUBLIC_UI.md)
