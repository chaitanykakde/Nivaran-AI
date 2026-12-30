# Notice-service activation

The API and Agent 1 read stored, eligible notices. The independent collector owns
external research and processing of central circular uploads. Enabling the API
alone leaves uploads queued and does not activate the collector.

The collector now has an explicit deployment mode:

```sh
python services/notice-collector/worker.py serve --official --deployment
```

Set `NIVARAN_OFFICIAL_NOTICES=1` and set
`NIVARAN_NOTICE_TARGET_DATABASE` to the intended application database. The target
must match both `DATABASE_URL` and the connected server's database identity; the
active schema must be `public`. Staging remains a separate, mutually exclusive
mode. Remote modes reject fixture operation and mark accidentally queued fixture
jobs degraded without loading fixture documents.

Central circulars enter only the `officer-upload` manual-review source. They are
not copied to every enabled upload source and cannot auto-resolve complaints.
An Addressal Officer must review the summary, scope and dates. Department-published
notices require an enabled official source matching their department, official
host and area; the publishing officer is recorded on the notice as well as in the
audit. Existing protected-case, physical-work, source, topic and expiry checks
continue to fence Agent 1's informational resolution.

`infra/docker/rollout_available.py stage` accepts
`--enable-official-notices --notice-database <explicit-database>` after image gates.
It starts the collector and checks its database/registry command before exposing
an enabled candidate API. The staged manifest carries the same flag to replacement
workers after the origin switch is verified. The original API stays available for
drain/rollback. No policy snapshot is activated by this rollout.

New official registry entries remain disabled. Registering a feed is not evidence
that its contents are current or approved. Do not enable the old synthetic QA
sources or extend expired validity dates. A source with no approved current notice
correctly yields no informational answer; physical service complaints continue
through the ordinary officer workflow.

Local evidence: 1,103 regression tests passed (43 optional skips), 40 dedicated
notice integration tests passed with their fixture API/database, and six rollout
ordering/private-environment checks passed. Isolated full policy/workflow
acceptance passed, including escalation and visual human approval. Cloud activation
and its measured results are recorded below after verification.
