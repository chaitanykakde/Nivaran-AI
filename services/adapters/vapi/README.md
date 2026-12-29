# Nivaran Vapi inbound voice adapter

Independent FastAPI process, no new backend routes,
database schema, phone channel or contact fields. Uses `APP` + `server_stt` and
the existing start/reply/edit/confirm contract. The backend's
`services/api/domain/goal_agent.py::_system_prompt` supplied language/scope/location
guidance; its JSON-only output and screen/photo/GPS instructions were replaced
for telephone use in [SYSTEM_PROMPT.md](SYSTEM_PROMPT.md). The existing EC2 now also
has an isolated, submission-disabled validation deployment; see
[DEPLOYMENT_STATUS.md](DEPLOYMENT_STATUS.md) for current activation status. No real
call or grievance is authorized by this deployment.

## Run locally

From the repository root (Python 3.11/3.12):

```sh
python3 -m venv services/adapters/vapi/.venv
services/adapters/vapi/.venv/bin/pip install -r services/adapters/vapi/requirements.txt ./packages/contracts ./packages/catalog
cp services/adapters/vapi/.env.example services/adapters/vapi/.env
# Privately supply the webhook credential and allowed Vapi assistant/org IDs.
# Default backend is loopback, never the deployed service.
services/adapters/vapi/.venv/bin/uvicorn vapi_adapter.main:app --app-dir services/adapters/vapi --env-file services/adapters/vapi/.env --host 127.0.0.1 --port 8002 --workers 1 --no-access-log
```

`GET /health` is process health only; `POST /webhooks/vapi` requires
`Authorization: Bearer <VAPI_WEBHOOK_SECRET>` before parsing any body.
An existing local intake API must be running separately. Do not point at production
or make calls until approved. The optional compose file is separate from the
existing stacks; container loopback does not reach the host API. For cohosting on
Linux, a host-network container with an explicit loopback bind can use the existing
host API; see DEPLOYMENT_PLAN.md. Do not expose container port 8002 publicly.

For the approved CloudFront private-origin route, the adapter instead binds the
existing EC2 **private** IPv4 on port 8002. Ingress is permitted only from CloudFront's
managed VPC-origin security group. The backend remains host loopback using Docker
host networking. No public HTTP origin, new VPC, domain purchase or new instance is used.

`VAPI_SUBMISSION_ENABLED=0` is the default and blocks the confirm POST even after
valid consent. Keep it off until authenticated final-transcript delivery/timestamps
with artifacts disabled are validated against an isolated stub. The specific
`submission_disabled_pending_stub_validation` result is reached only after the
fresh caller-consent check passes. Enable submission separately only after review.

## Vapi dashboard

1. Reuse the existing assistant and published tools. Do not create duplicate tools.
   [tools.example.json](tools.example.json) contains five individual synchronous
   Function tool definitions. Use each `function.parameters` in the parameter editor.
   All property types are primitive; optional values are omitted, not nullable unions.
   Length/default rules remain server-enforced. `additionalProperties:false` is
   supported by the user's successfully published start/reply tools. Their dashboard
   publication is user-reported, not an API verification by this adapter.
2. After an approved HTTPS endpoint exists, configure the **assistant Server URL and
   every tool's Server URL** to the same `/webhooks/vapi` address. Set a **saved Custom
   Credential** (Bearer Token, header `Authorization`, Include Bearer Prefix on).
   Its token must privately match `VAPI_WEBHOOK_SECRET`. No Vapi private API key is
   needed by this adapter. Do not put any credential in prompts, arguments or URLs.
3. Assistant **Server Messages**: `tool-calls`, `transcript`, `status-update`.
   `transcript` delivers live partial/final transcriber events. The final event is
   `message.role=user`, `message.transcriptType=final`, with Unix millisecond
   `message.timestamp` and the `message.call` object. The adapter also accepts the
   documented final-only event type `transcript[transcriptType="final"]`.
   Configuring only tool URLs does not send these independent events.
4. Keep audio/video recording, logging, PCAP and transcript **artifacts** disabled:
   `artifactPlan.transcriptPlan.enabled=false` is artifact retention configuration,
   separate from live server-message subscriptions. Keep a live transcriber selected.
   The mocked tests verify consent using live events without any artifact object;
   they cannot prove Vapi's hosted delivery. Before any production submission,
   separately authorize a controlled test of event delivery, timestamps and auth.
   Missing/reordered events fail closed; artifacts must not be enabled to work around it.
5. Paste SYSTEM_PROMPT.md. Attach the existing five tool IDs in `model.toolIds`.
   [assistant.patch.example.json](assistant.patch.example.json) is a **partial settings
   template**: preserve the assistant's selected model/provider/voice when merging it.
   Inbound phone calls (`call.type=inboundPhoneCall`) and dashboard/browser calls
   (`call.type=webCall`) are allowed with identical auth, isolation and consent guards.
   Outbound calls remain rejected. Assign the saved assistant to an
   existing inbound number only after approval. No live call has been run here.
6. Set **both assistant and tool server timeouts to 45 seconds**; reopen and verify
   saved settings (the user's editor reverted 45 to 20). Backend timeout is 20 seconds.
   The generated optional retry plan repeats the same tool call IDs; never retry a
   write by inventing a new ID. Static-IP Vapi delivery can cap requests at 10 seconds;
   that mode requires a shorter measured backend deadline and separate validation.

### Natural voice settings

Keep the user's existing voice if satisfactory; no new voice subscription is needed
for the adapter itself. Choose a voice licensed for the caller's language, with
English/Hindi/Marathi pronunciation checked separately. Vapi documents Deepgram
`nova-3`, language `multi`, as one multilingual transcriber option; provider support
for Marathi must be validated before promising it. Prefer short replies and default
turn-taking first, then tune interruption/endpointing for the actual voice.

If already entitled to ElevenLabs, an **optional** voice configuration is
`provider=11labs`, your existing `voiceId`, and `speed=0.95` on a model that supports
speed. Vapi notes newer Eleven models may ignore speed. Do not buy/enable providers
under the user's free-only requirement. The assistant must identify itself as AI.

## Security, confirmation and failure behavior

- Server-authenticated Vapi call ID + assistant/org allowlist + inbound call type
  bind state. Tool arguments cannot supply a draft ID, stream/receipt capability,
  identity, backend URL or consent Boolean. Optional `X-Call-Id` must match the body.
- One process/worker only. Per-call locks serialize tools and transcript events;
  different calls have separate sessions. One tool per request is executed; batches
  receive a result/error for every ID without executing their operations.
- Review requires `AWAITING_CONFIRM`. The caller must then say an exact explicit
  phrase, verified from a **new authenticated final user transcript** timestamped
  after review. Partial/assistant/filtered/negative/bare-yes text cannot authorize.
  A subsequent caller transcript revokes consent; edits/replies revoke the review.
  Confirmation expires after 120 seconds and is consumed before the confirm POST.
- Supported phrases are English "Yes, submit my grievance" / "Yes, file my complaint",
  Hindi "हाँ मेरी शिकायत दर्ज करें" / "हां मेरी शिकायत दर्ज करें", Marathi
  "हो माझी तक्रार नोंदवा". Spacing, case and punctuation normalize, not meaning.
- Same-call repeated tool IDs replay their cached results. Changed arguments under
  the same ID are rejected. A second start cannot open another draft in that call.
  Completed confirm calls return the cached tracking ID without another backend write.
- HTTP timeouts, transport errors, redirects, 5xx or invalid success payloads block
  all further writes for that call (`UNCERTAIN`). No automatic backend retries.
  The current API revokes the stream capability on commit and has no confirm
  idempotency-recovery endpoint, so exactly-once recovery after a lost response is
  unavailable. Human reconciliation is required; never tell the caller no case exists.
- State has 30-minute absolute / 10-minute idle limits, a 5-second cleanup loop,
  bounded sessions and operation caches, and immediate capability cleanup on call end.
  Idle/end tombstones prevent resurrection. Calls predating this process are rejected
  after restart. No reload/multiple workers/rolling restarts during active calls.
- Capabilities are transient in process memory, never tool results or persistent
  storage. Receipt capability is destroyed at expiry/end; **there is no later guest
  private-access handoff in this voice integration**. Only the public GRV reference
  is spoken. SMS/email-on-creation is not added.
- No request/transcript/exception logging; access logging is disabled in supplied
  launch commands. Outbound HTTP debug logging is suppressed. Backend errors are
  reduced to fixed codes; request size is capped. Existing PII scrubbing is reused
  before forwarding, but it does not guarantee removal of person names. Vapi, model,
  transcriber and the backend remain processors of the call content; artifact toggles
  alone do not establish organization/provider zero-data-retention guarantees.

## Offline checks

```sh
.venv/bin/python -m pytest services/adapters/vapi/tests -q
PYTHONPATH=services/adapters/vapi:packages/contracts:packages/catalog .venv/bin/python services/adapters/vapi/generate_templates.py
```

Tests mock all backend HTTP, do not require secrets or a Vapi SDK, and create no real
grievances. See [DEPLOYMENT_PLAN.md](DEPLOYMENT_PLAN.md) for the pending host/edge changes.

Official references (checked during implementation): [Function tools](https://docs.vapi.ai/tools/custom-tools),
[server events and retries](https://docs.vapi.ai/server-url/events),
[server credentials](https://docs.vapi.ai/server-url/server-authentication),
[artifact settings](https://docs.vapi.ai/assistants/call-recording),
[multilingual setup](https://docs.vapi.ai/customization/multilingual),
[ElevenLabs voice options](https://docs.vapi.ai/providers/voice/elevenlabs).
