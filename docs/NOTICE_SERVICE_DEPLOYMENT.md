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

## Cloud evidence for release 5c4ad3d

The exact image passed its build, release gate and disposable-schema full
policy/workflow gate on the existing cloud database host. A separate real-model
cloud run passed department publication/deduplicated upload, actual intake →
Agent 1 → cited informational resolution → citizen confirmation, unrelated-area
outage remaining open for human work, and source-aware intake. Those cases used
an isolated schema which was removed afterward.

The public CloudFront API now serves the new image on origin port 8006. Candidate
read-only checks returned 200 for all 35 officer endpoints across Duty,
Supervisor, Senior, Addressal and Super Admin roles. The live collector consumed
one explicitly labeled synthetic circular uploaded through the public API. The
file downloaded byte-for-byte, department review returned 403, and Addressal
rejection returned 200. Its final state is REJECTED; it cannot answer citizens.
The initial permission probe sent an invalid empty object and correctly received
422; its corrected no-body request verified the intended 403 authorization gate.

The old two synthetic QA notices are EXPIRED. No official sources are enabled,
so no unverified feed has been authorized to publish department notices or drive
automatic answers. Central manual-review uploads are enabled, and the queue was
empty after the test. Genuine feed registration/verification remains required.

A read-only audit after activation found V4 still active, 61 open cases, zero
policy/routing/deadline/privacy/review mismatches, and 84 valid owner mappings.
Sixty cases still need citizen information and 28 deadlines require actual
service work; deployment does not manufacture those answers or repairs.

Final worker handover completed: API, eight background workers and collector all
running release 5c4ad3d with notices enabled and zero recorded restarts. All 35
post-handover officer endpoint checks returned 200. Public availability sampling
recorded 252 successful requests and zero failures over 616 seconds across citizen,
officer and category endpoints. This is sampled evidence, not a guarantee of
continuous or future uptime. The previous API remains running for rollback.
