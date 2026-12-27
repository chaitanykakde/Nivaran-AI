# Local incident-agent verification

The local database was preserved. The final D020 fixture `INC-2026-000039` (`GRV-2026-954388`) was
submitted through the citizen API and acknowledged through its private receipt.
It exercised outbox enrichment, policy routing, planner dispatch, department
authorization, dependency blocking, critical SLA deduplication, completion
verification, and citizen confirmation. Planner and judge results for the
workflow test used deterministic fixtures. Both officer roles also signed in
and opened their respective workspaces in local Chrome. A separate case
(`GRV-2026-954387`) rejected missing proof twice without model calls,
escalated to Addressal, and blocked further automated submissions.

## Historical Gemini baseline

Before the DeepSeek switch, eight labeled synthetic requests ran against `gemini-3.5-flash-lite`.
Accuracy below is exact agreement with those labels. This sample is too small
for a production estimate.

| Agent | Agreement | Input tokens | Output tokens | Mean latency | Estimated mean USD per call |
| --- | ---: | ---: | ---: | ---: | ---: |
| Planner | 2/3 | 2,598 | 622 | 1.94 s | 0.000778 |
| Completion Judge | 5/5 | 4,994 | 284 | 2.45 s | 0.000442 |
| Combined | 7/8 | 7,592 | 906 | 2.26 s | 0.000568 |

The Planner matched the compound and unclear-jurisdiction cases. It escalated
the routine single-department repair. The Judge matched one documented pass,
two text revisions, one image pass, and one image revision. An earlier model
run returned HTTP 503 for one request. The table is the final complete run.

The estimate uses standard paid rates of USD 0.30 per million input tokens and
USD 2.50 per million output tokens, including thinking tokens when reported.
The two image-judge calls averaged USD 0.000828 each. A rough modeled D020
cost is USD 0.002434 for one average Planner call and two image-judge calls.
This excludes intake, embeddings, retries, and hosting. The local watchdog
makes zero model calls. [Gemini pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite)

The reusable scripts are `scripts/smoke_incident_agents.py` and
`scripts/benchmark_incident_agents.py`. Run them from the repository root with
`PYTHONPATH="$PWD:$PWD/services/api"`.
The smoke script requires the isolated loopback `nivaran_desk` database and
a local API with the features enabled. The benchmark now sends only synthetic inputs to DeepSeek. The Gemini results above are a historical baseline and do not measure the current provider.

## Government rollout configuration

DeepSeek remains the default for text planning and text judging. Set
`DEEPSEEK_VISION_MODEL` when the approved DeepSeek endpoint has image support.
An explicitly configured `GEMINI_VISION_MODEL` supplies the alternative image
backend. Protected photos bypass external intake assessment and judging.
Component 2 retains its existing embedding provider configuration.

Use `NIVARAN_AUTONOMOUS_WORK_ORDER_CLOSURE=0` for the initial rollout.
Passing evidence goes to Addressal for sign-off, with the original evidence
and advisory verdict available for review. The Docker Compose
`incident-agents` profile defines the planner and judge workers.

Before a government go-live, verify the deployment environment's external
evidence processing authorization, configured storage and retention, credential
ownership, operational alerts, backup restoration, and the expected load.
The local fixture and synthetic model benchmark do not establish these.

## Completed staging fixture and sustained reads

Staging grievance `GRV-2026-000024` under `INC-2026-000144` received fresh,
clearly labeled synthetic after-repair evidence after the initial model
requested a revision. Addressal took over the case and reviewed the synthetic
exhibit. The department submitted completed work, Addressal approved, and the
private citizen confirmation set the grievance and incident to `CLOSED`.
The test used a short-lived replacement receipt because the original smoke run
did not retain its receipt. The replacement was revoked after verification.

Through CloudFront, the paced staging test performed 117 authenticated
reads in 178.7 seconds at 39 requests per minute. It covered the Addressal
queue, SLA watchlist, and department work-order inbox. All returned HTTP 200.
End-to-end p95 was 866.1 ms. This exercised reads below the configured
60 requests per minute limiter. It did not exercise government peak
traffic, sustained writes, or simultaneous uploads and agent calls.

The staging logical backup was restored into an isolated PostgreSQL instance.
The deployment snapshot was available and encrypted. The alerting check
identified a dead-letter message for an earlier synthetic case. PostgreSQL
confirmed that exact event was already replayed and routed, so the event was
acknowledged. SQS reported zero visible and in-flight messages. The agent
readiness probe reported zero pending or failed Planner and Judge jobs.
