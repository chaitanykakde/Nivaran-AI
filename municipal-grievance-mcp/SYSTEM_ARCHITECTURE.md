# System architecture

Citizen → ChatGPT / Gemini-compatible client → OAuth 2.1 + Streamable HTTP → independent MCP container → existing FastAPI REST APIs → existing PostgreSQL and workers.

The MCP server imports no backend business logic or database models. `municipal_api.py` makes fixed REST calls with bounded timeouts and no automatic POST retry. `service.py` translates the backend draft lifecycle. Classification remains in `/api/intake/agent/analyze`; catalogs remain under `/api/reference/*`.

## Account connection
The official MCP Python SDK supplies OAuth authorization/token/registration/revocation routes, PKCE checks and resource metadata. `oauth.py` bridges its consent form to the existing citizen `/login` and `/me` APIs. A citizen signs in on the municipal HTTPS site, not in an AI prompt. Opaque grants are generated randomly, indexed by hashes, scoped to a client, and stored encrypted in a dedicated Redis volume. Passwords are forwarded transiently and never saved. Refresh rotates both tokens, is bounded by the backend session expiry, and cannot escalate scope. Password reset invalidates backend sessions, which are checked during MCP authentication.

## Registration
1. Classify and fetch actual catalogs.
2. Prepare a draft with a stable UUID message ID, namespaced by validated actor.
3. Return backend questions and collect location/landmark details through replies.
4. Return the backend review and a signed 15-minute confirmation ticket bound to actor, draft and capability hash.
5. Show the review and obtain explicit citizen confirmation.
6. Confirm the same draft; return only the actual backend GRV/status/receipt.

The backend transaction remains the final duplicate-prevention boundary. A lost start response cannot recover its one-time capability: report the incomplete operation and do not invent success. A lost confirmation response must never lead to automatically creating a second draft. Backend restart can make confirmation retries return an error rather than replay a receipt; durable receipt recovery is an existing API gap.

## Status and email
MCP checks `/api/citizen/grievances` membership before fetching case status. Service tokens cannot read private status. Anonymous external status needs an approved receipt-verification read API and is currently unavailable. A database trigger records account-linked status changes in the existing outbox for every writer. The dispatcher resolves verified account email and invokes Brevo; failures retry with backoff. No additional grievance tables are created.

## Deployment
Separate non-root Docker container on the existing EC2 host. Dedicated persistent Redis is OAuth/session infrastructure, not a grievance database. CloudFront terminates public HTTPS, forwards auth and disables caching. EC2 MCP ingress is limited to CloudFront origin ranges. Internal REST traffic stays on the existing Docker network. This retains the existing single-host availability limitation.
