# Nivaran AI — Client Integration Guide (Web & Mobile)

For `apps/web` (Next.js PWA) and `apps/mobile` (Flutter) developers integrating the backend.
All endpoints are **live and verified**.

## Base URL
```
http://43.205.217.182:8000
```
> Put this in an env var (`NEXT_PUBLIC_API_BASE_URL` / Flutter `--dart-define=API_BASE_URL=`).
> The dev instance's IP can change on restarts; don't hard-code it. Health check: `GET /health` → `{"status":"ok","service":"api","part":1}`.

## Client environment (dev) — this is ALL a client needs
```bash
# web (apps/web)
NEXT_PUBLIC_API_BASE_URL=http://43.205.217.182:8000
NEXT_PUBLIC_DEEPGRAM_API_KEY=<your own Deepgram key>   # client-side STT
# mobile (apps/mobile, via --dart-define)
API_BASE_URL=http://43.205.217.182:8000
DEEPGRAM_API_KEY=<your own Deepgram key>
# ONLY if you build the officer/admin screen (not the citizen app)
OFFICER_API_TOKEN=<officer token — request from the backend/ops team, never commit it>
```
**Never put backend secrets in a client app** (`DEEPSEEK_API_KEY`, `GEMINI_API_KEY`, `DATABASE_URL`/RDS password, AWS keys, `NIVARAN_*`, `LANGFUSE_*`) — they are server-side only and would be exposed to users.

## Conventions
- **Content-Type:** `application/json` for all request bodies; all responses are JSON.
- **Errors:** `{"detail": "<message>"}` with a 4xx/5xx status. Validation errors → `422` with `{"detail":[...]}`.
- **No raw audio, ever.** Do speech-to-text on the **client** (Deepgram or on-device) and send the **transcript text**. The server never receives audio.
- **One-time tokens:** `stream_token` and `receipt_token` are returned **once**. Keep them in memory/secure storage; the server stores only hashes. Never log them.

## Auth model (there is no login for citizens)
| Token | Where you get it | Used for |
|---|---|---|
| `stream_token` | returned by `POST /start` (once) | `reply`, `edit`, `confirm` — send as `?stream_token=...` **or** header `Authorization: Bearer <stream_token>` |
| `receipt_token` | returned by `POST /confirm` (once) | guest `feedback` (Confirm/Dispute) on a grievance |
| officer bearer | provisioned out-of-band | `/api/admin/*` only (`Authorization: Bearer <OFFICER_API_TOKEN>`) |
Public (no auth): `GET /health`, `GET /api/grievances/{grv}`, `POST /api/intake/agent/analyze`.

---

## Citizen intake flow (the main journey)
```
start ──> (NEEDS_INFO, questions[]) ──> reply ... ──> (AWAITING_CONFIRM) ──> [edit?] ──> confirm ──> #GRV + receipt
                                                                                           │
public:  GET /api/grievances/{grv}  (status)        feedback (Confirm/Dispute, needs receipt) ◀┘
```

### 1) POST `/api/intake/session/start`
Open a draft. Returns the one-time `stream_token`.
```jsonc
// request
{ "channel": "WEB", "message_id": "<client-unique-id>", "text": "Garbage piling up and drain blocked near market" }
// 200
{
  "draft_id": "uuid",
  "status": "NEEDS_INFO",              // DRAFT | NEEDS_INFO | AWAITING_CONFIRM | SUBMITTED | EXPIRED
  "loop_round": 0,
  "stream_token": "KEEP-THIS-IN-MEMORY",
  "draft_card": {
    "category_id": "C006", "category_label": "Drainage ...",
    "responsible_department_id": "D003",
    "broad_location_taluka": null, "broad_location_locality": null,
    "urgency": "MEDIUM",               // LOW | MEDIUM | HIGH | CRITICAL
    "privacy_mode": "ANONYMOUS",       // ANONYMOUS | MASKED_RELAY | IDENTIFIED
    "anon_relay_token": null,          // "ANON-xxx" when MASKED_RELAY (sensitive cases)
    "scrubbed_summary": "Garbage piling up ... [PHONE]"
  },
  "questions": ["Which taluka or landmark?", "When did it start / how urgent?"], // <= 3, show these
  "missing_required_fields": ["broad_location_taluka"],
  "expires_at": "2026-12-25T...Z"      // 24h TTL from last activity
}
```
- `channel`: `WEB` | `APP` | `WHATSAPP`.
- `message_id`: a **client-generated unique id** per message — used for idempotency (a retry with the same `message_id` returns the same draft and `stream_token: null`).

### 2) POST `/api/intake/session/{draft_id}/reply?stream_token=...`
Answer the clarification questions. Repeat until `status` is `AWAITING_CONFIRM` (max 3 rounds).
```jsonc
// request
{ "message_id": "<unique>", "text": "it is in Ardhapur" }
// 200 -> same DraftSessionResponse shape; status flips to AWAITING_CONFIRM when complete
```

### 3) PATCH `/api/intake/session/{draft_id}/edit?stream_token=...` (optional)
Let the citizen correct the card before confirming.
```jsonc
// request (any subset)
{ "category_id": "C006", "broad_location_locality": "Main Rd", "urgency": "HIGH", "scrubbed_summary": "..." }
// 200 -> updated DraftSessionResponse
```

### 4) POST `/api/intake/session/{draft_id}/confirm?stream_token=...` (no body)
Commits the grievance. Returns the **one-time** `receipt_token`.
```jsonc
// 200
{
  "grievance_id": "GRV-2026-000004",   // show as #GRV; this is the citizen's tracking id
  "status": "SUBMITTED",
  "receipt_token": "SHOW-ONCE-copyable/downloadable",
  "langfuse_trace_url": null,
  "submitted_at": "2026-12-24T...Z"
}
```
> After confirm, the `stream_token` is revoked. Prompt the user to **save the `#GRV` id and `receipt_token`** (copy/download) — the receipt is required to Dispute later.

### 5) GET `/api/grievances/{grievance_id}` (public, no auth)
Status lookup by `#GRV`. No identity is exposed.
```jsonc
// 200
{ "grievance_id":"GRV-2026-000004","status":"SUBMITTED","category_id":"C006","category_label":"...",
  "responsible_department_id":"D003","broad_location_taluka":"Ardhapur","priority":"HIGH",
  "scrubbed_summary":"...","submitted_at":"..." }
```

### 6) POST `/api/grievances/{grievance_id}/feedback`
Citizen confirms resolution or disputes. **Guests must send the `receipt_token`** (→ 403 without a valid one).
```jsonc
// request
{ "decision": "CONFIRM", "receipt_token": "<from confirm>", "note": "optional" }   // decision: CONFIRM | DISPUTE
// 200
{ "grievance_id":"GRV-2026-000004","status":"IN_REVIEW","accepted":true }          // DISPUTE -> DISPUTED
```

---

## AI analyze endpoint (optional, for previews/triage) — public
`POST /api/intake/agent/analyze` runs the LLM intake agent on free text and returns routing + policy, without creating a draft. Good for a "preview category" UX.
```jsonc
// request
{ "text": "Exposed electric wire sparking near school", "channel": "WEB" }
// 200
{ "mode":"llm_agent", "category_id":"C010", "category_label":"Street Lighting and Electricity / Exposed wire ...",
  "department_id":"D005", "urgency":"CRITICAL", "privacy_mode":"MASKED_RELAY", "anon_relay_token":"ANON-...",
  "confidence":0.97, "human_review":true, "sensitive":true, "identity_hiding":false,
  "broad_location_taluka":null, "questions":[], "scrubbed_text":"Exposed electric wire ...", "audit":{...} }
```

## Officer / Admin (not for the citizen app) — bearer token required
- `GET  /api/admin/grievances/{grievance_id}` → triage view (401 no token, 403 wrong token).
- `POST /api/admin/grievances/{grievance_id}/reopen` → `DISPUTED` → `IN_REVIEW`.

---

## Client-side rules & UX notes
1. **STT on the client.** Capture voice → Deepgram/on-device → send `text` only. Never upload audio.
2. **Keep tokens in memory** (not localStorage long-term if avoidable). Show the `receipt_token` once with copy + download.
3. **Drive UI off `status`:** `NEEDS_INFO` → show `questions`; `AWAITING_CONFIRM` → show the `draft_card` + Confirm button; `SUBMITTED` → show `#GRV` + receipt.
4. **Respect `privacy_mode`:** if `MASKED_RELAY`, show the `ANON-xxx` alias, never ask for identity.
5. **24h TTL:** a draft expires (`expires_at`); handle `EXPIRED`/404 by restarting.
6. **PII:** the server scrubs phone/email/IDs to `[PHONE]`/`[ID_REF]`/`[ADDR_REF]` — the `scrubbed_summary` you render is already clean.
7. **Enums (don't invent values):** `Channel` WEB|APP|WHATSAPP · `Urgency` LOW|MEDIUM|HIGH|CRITICAL · `PrivacyMode` ANONYMOUS|MASKED_RELAY|IDENTIFIED · category `C001..C030` · department `D001..D020` (D020 = fallback) · `#GRV` = `GRV-YYYY-NNNNNN`.

## ✅ Access & CORS (ready to use)
- The API is **public** — reachable from any network, so your dev machine/app can hit it directly.
- **CORS is enabled** (wildcard origin in dev; set `CORS_ALLOW_ORIGINS` to your web origin(s) for prod). Browser apps and mobile both work.
- **Plain HTTP for now (no TLS).** A production web app served over **HTTPS** cannot call an `http://` API (browser "mixed content" block) — use a domain + HTTPS for prod. Mobile and local (`http://localhost`) dev are unaffected.
- The dev instance **IP can change** on restart — always read the base URL from an env var.

## Quick snippets
**fetch (web):**
```js
const API = process.env.NEXT_PUBLIC_API_BASE_URL;
const start = await fetch(`${API}/api/intake/session/start`, {
  method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ channel: "WEB", message_id: crypto.randomUUID(), text }),
}).then(r => r.json());
const { draft_id, stream_token } = start;
await fetch(`${API}/api/intake/session/${draft_id}/reply?stream_token=${stream_token}`, {
  method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ message_id: crypto.randomUUID(), text: answer }),
});
const commit = await fetch(`${API}/api/intake/session/${draft_id}/confirm?stream_token=${stream_token}`, { method: "POST" }).then(r => r.json());
// save commit.grievance_id + commit.receipt_token
```
**Dart (Flutter):**
```dart
final api = const String.fromEnvironment('API_BASE_URL');
final start = jsonDecode((await http.post(Uri.parse('$api/api/intake/session/start'),
  headers: {'Content-Type': 'application/json'},
  body: jsonEncode({'channel': 'APP', 'message_id': uuid.v4(), 'text': text}))).body);
final draftId = start['draft_id']; final token = start['stream_token'];
```
