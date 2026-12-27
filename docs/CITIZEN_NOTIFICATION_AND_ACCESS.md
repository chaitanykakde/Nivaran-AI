# Nivaran AI — Citizen Notification & Access Design

Design for two things the resolution layer depends on but deliberately leaves pluggable:
1. **`notify_citizen`** — how the system tells a citizen what's happening (channel TBD by the team).
2. **Citizen access** — how a citizen views / confirms / disputes a grievance: **logged-in account** *or* **anonymous via the tracking number**.

> Status: the backend ships a pluggable `Notifier` with an **audit-only** default (records the message, sends nothing). The channel (email / bot / SMS) is the team's to build against this interface. Anonymous tracking already works today; registered-citizen login is specified here for implementation.

---

## 1. `notify_citizen` — channel is deferred, interface is fixed

### What a notification contains (PII-safe)
`grievance_id` (#GRV) · handling `department` name · `SLA` / due date · current `status` · the next step (e.g. "Water Supply will inspect the leak") · for a confirmation request, a confirm/dispute link or the tracking instructions. **Never** include raw phone, name, or exact address; sensitive / identity-hiding cases use the masked relay (`ANON-xxx`) only.

### Interface the resolution layer calls
```
Notifier.send(grievance_id, template, context) -> delivery_id | None
templates: TICKET_CREATED, TASK_UPDATE, SLA_NEAR_BREACH, CONFIRMATION_REQUEST, RESOLVED, REOPENED
```
Default implementation = **`AuditNotifier`**: writes a PII-free `outbox`/audit record only. Every call is idempotent per (grievance_id, template, task_state) so retries never double-send.

### Channels the team can implement (pick later)
| Channel | Needs | Notes |
|---|---|---|
| **Email** | an email provider (SES/SMTP) + the citizen's email (collected only from **logged-in** citizens; intake is anonymous today) | best for registered users; template → HTML/text |
| **Bot / WhatsApp / SMS** | a messaging provider + opt-in phone (masked-relay for sensitive) | a separate bot service subscribes to the outbox and sends; a WhatsApp webhook pattern was prototyped earlier and can be revived |
| **In-app Track page** | nothing extra | the citizen reads status/next-step on the public Track page (see §2); works for anonymous users with no send at all |

**Recommended rollout:** keep `AuditNotifier` now → add the **in-app Track page** surfacing (zero new infra, works for everyone) → add **email for logged-in citizens** → optionally a **bot** for proactive push. Each is just another `Notifier` behind the same interface; the resolution layer doesn't change.

---

## 2. Citizen access — login OR anonymous tracking number

Two citizen types must both be able to **track** and **confirm/dispute** their grievance.

### 2a. Anonymous citizen — via the tracking number (works today)
- On submit, the citizen gets a **tracking number** = `grievance_id` (#GRV-YYYY-NNNNNN) + a one-time **`receipt_token`** (shown once).
- **Track:** `GET /api/grievances/{grievance_id}` (public, no identity exposed).
- **Confirm / Dispute:** `POST /api/grievances/{grievance_id}/feedback` with the `receipt_token` (guards the action; logged-in users bypass the token).
- Tokens are stored only as SHA-256 hashes. This path requires no account and is the privacy-preserving default.

### 2b. Registered citizen — via login (to implement)
Goal: a citizen can create an account, log in, see **all** their grievances, and confirm/dispute **without** re-entering the receipt token.

**Data**
- `citizens` table: `citizen_id`, `email` (or phone), `password_hash` (bcrypt/argon2) **or** OTP-based, `created_at`. Store no grievance PII here.
- Link: add `citizen_id` (nullable) to `grievances`. At intake, if a logged-in session is present, stamp `citizen_id`; anonymous submissions leave it null (still reachable by tracking number).

**Endpoints**
- `POST /api/citizen/signup` {email, password} → account (email verification optional later).
- `POST /api/citizen/login` {email, password} → short-lived JWT (citizen role). (Or `POST /api/citizen/otp/request` + `/otp/verify` for phone OTP — preferred for low-friction civic use.)
- `GET /api/citizen/grievances` (Bearer citizen JWT) → the caller's own grievances (by `citizen_id`).
- Confirmation authorization becomes: **a valid citizen JWT whose `citizen_id` owns the grievance** OR **a valid `receipt_token`**. (The existing `is_authenticated` bypass in the feedback endpoint is the hook.)

**Linking an anonymous ticket to an account (optional):** a logged-in citizen can "claim" a past anonymous ticket by entering its `receipt_token` once → sets `citizen_id`.

### Authorization matrix
| Action | Anonymous | Logged-in citizen |
|---|---|---|
| Track one grievance | `GET /grievances/{id}` (public) | same, or via `GET /citizen/grievances` |
| Confirm / Dispute | needs `receipt_token` | citizen JWT (owns it) — no token needed |
| See all my grievances | — (one at a time by #GRV) | `GET /citizen/grievances` |

### Privacy & security
- Keep intake anonymous by default; login is **opt-in**. Sensitive / identity-hiding grievances stay masked (`ANON-xxx`) regardless of login — never expose identity to officers.
- Citizen JWT is separate from the **officer** token (`/api/officer/*`); never mix scopes.
- Rate-limit signup/login/OTP; store secrets hashed; HTTPS only; never log tokens.

---

## 3. How this plugs into the resolution layer
- The AI/human solver calls `notify_citizen(...)` at TICKET_CREATED, TASK_UPDATE, SLA_NEAR_BREACH, CONFIRMATION_REQUEST, RESOLVED, REOPENED — today those land in the audit/outbox (`AuditNotifier`); add a channel later with no solver change.
- `request_citizen_confirmation` + the citizen's reply use the access model in §2: the citizen confirms via **login** or the **tracking number**; on confirm the AI/officer closes the ticket, on dispute it reopens to the human path.

*Related: the resolution architecture (AI vs human solver paths, playbook, department tasks), `docs/API_INTEGRATION.md`, `docs/ADMIN_DASHBOARD_ARCHITECTURE.md`.*
