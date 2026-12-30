# Shared contracts

Python contracts live in `nivaran_contracts/`; browser wire types live in
`types/policy.ts`. API schemas are generated from the Pydantic models.

## Policy IDs: V1 through V4

API cards, edits, tracking responses and submission events use `CategoryId` and
`DepartmentId`, validated strings rather than closed enums. By default they accept
the supplied vocabulary (C001–C060 and D001–D028) and reject unknown/malformed IDs.
They do not activate policy, assign a department or authorize an action.

| Snapshot | Categories | Departments |
| --- | --- | --- |
| V1 | C001–C030 | D001–D020 |
| V2 | C001–C040 | D001–D028 |
| V3 | C001–C050 | D001–D028 |
| V4 | C001–C060 | D001–D028 |

For exact snapshot membership, the trusted server reader supplies validation context:

```python
from nivaran_contracts import DraftCard, PolicyCodeSet

card = DraftCard.model_validate(
    {"category_id": "C040", "responsible_department_id": "D021"},
    context={"policy_codes": PolicyCodeSet.for_version("V2")},
)
```

`PolicyCodeSet.for_version` describes the supplied datasets, not the active version.
A future snapshot reader can construct `PolicyCodeSet` from its validated row IDs,
including non-contiguous IDs, without changing enums. Never build this context from
citizen input. A payload `policy_version` is metadata, not permission to activate it.
Format constraints appear in JSON Schema; snapshot membership is enforced by Python
validators and authoritative service lookups. Current category edits still reject IDs
absent from the current intake catalog.

Legacy `CategoryCode`, `DepartmentCode`, `CATEGORY_CODES` and `DEPARTMENT_CODES`
retain their original V1 values for callers using enum members or `.value`.
Lifecycle, privacy, urgency, channel and D020 fallback values remain unchanged.

## Optional policy contracts

`PolicyFieldDefinition` describes a normalized `fields.csv` row. `PolicyFieldError`
returns only field ID and missing/invalid code, never rejected citizen values.
`PolicyDecision` describes effective routing, review/privacy, required fields,
evidence mode and escalation windows; it rejects contradictory protection flags.
These are contracts, not an importer, policy evaluator or activation service.

Draft responses can carry `policy_version`, `field_definitions`, `policy_answers`
and `field_errors`. Confirmation/tracking responses and submission/incident events
can carry an optional policy version. Default empty metadata is omitted from legacy
JSON output. Actual metadata must come from the later policy engine. Update strict
consumers before enabling metadata in a staged deployment.

Answers preserve JSON types, including `false`, zero and strings. The transport
schema accepts JSON scalar answers; required-field/range evaluation is performed
by `nivaran_catalog.policy_evaluator`, not by the transport schema. Definition
validation already rejects malformed ranges/choices.
Version metadata is separate from event schema, workflow and submission versions.

`PolicyEvaluation` is the shared evaluator's detailed result: effective department
and mock duty label, date/timestamp deadline, review/privacy, follow-up errors,
evidence requirements and escalation windows. It never includes citizen answer
values and always has `closure_authorized=false`. Its frozen top-level fields and
snapshot checksum identify an assessment, not a case mutation or action permission.

## Token and audio contracts

- Payloads may carry transcript text. They must not carry raw Web/App audio.
- `stream_token` and `receipt_token` appear in client responses only. Persistence specs use SHA-256 hashes (`stream_token_hash`, `receipt_token_hash`).

Run offline checks with `.venv/bin/python -m pytest packages/contracts/tests` from
the repository root. No desktop dataset or external service is needed by the tests.
