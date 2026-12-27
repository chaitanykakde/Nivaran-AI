# Local connector diagnostics (not deployed)

The public MCP endpoint is `https://dq8boqvd8dkmu.cloudfront.net/mcp`.
No production grievance was created, account credential created/reset, or live OAuth registration performed during this diagnostic. No secrets are included here.

## Observed server and client evidence

The existing server advertised nine tools. Categories were available as nested data through `get_departments`, but there was no standalone `get_categories` action. This is a concrete catalog gap for a client requesting that action. It does not prove why ChatGPT reported *no matching connector action*: an unattached app, stale tool catalog, or failed connection may produce that result too.

Read-only inspection found registered clients for both ChatGPT and Google with reference scope enabled, and no retained access/refresh records at inspection time. The latter shows no currently retained authenticated linkage, not the precise reason an earlier exchange failed. Recent sampled logs contained no matching known token/host-validation errors. Public OAuth metadata, PKCE support and CloudFront routing were present. No evidence established that a CloudFront routing change or authentication bypass was needed.

The consent page used one CSRF cookie name for every connection transaction. In the same browser, opening a second consent tab overwrote the first tab's cookie. Submitting the first tab then failed validation. A local regression reproduces this concurrent-tab condition. This is a real server defect that can interrupt account linking; it is **not proof that this was the cause of the reported Gemini attempt** without its exchange trace.

## Local changes

- Added `get_categories`: authenticated, reference scope, read-only, forwarding the existing backend reference endpoint and its verified IDs.
- Scoped consent cookie names to a hash of each request handle. Each nonce remains bound to its own transaction; replay, cross-tab nonce substitution and missing-cookie submissions remain rejected. Cookies remain Secure, HttpOnly and SameSite=Lax.
- Added offline regression tests for two simultaneous consent pages, invalid/replayed nonces, and the categories endpoint and discovery metadata.
- Updated expected tool count to ten. OAuth scope checks, PKCE, refresh rotation and backend account validation remain enabled.

## Validation

33 targeted tests passed using mocked backend/Redis or in-process ASGI/TestClient fixtures:

```
.venv/bin/python -m pytest municipal-grievance-mcp/tests/test_oauth_bridge.py municipal-grievance-mcp/tests/test_oauth_ingress.py municipal-grievance-mcp/tests/test_municipal_mcp.py -q
```

These are local interoperability and regression tests. They do not establish a successful live ChatGPT or Gemini connection. Local fixes have intentionally not been deployed or included in the website GitHub commit under the connector-specific restriction.

## Remaining live steps

1. Review and separately authorize publishing the local MCP changes when ready.
2. Have the person handling account setup refresh the tool catalog/reconnect the app at the endpoint above. Use the intended citizen account; officer/admin logins are a different system. Do not assume documented seed passwords match current accounts.
3. Connect one client at a time initially. Verify the exact redirect and exchange result in sanitized logs (endpoint, status and error code only; never credentials, codes, tokens or authorization headers).
4. In ChatGPT, attach/enable the app in the test conversation, then request `get_categories`. A visible installed app alone does not establish that its tools are available in that conversation.
5. In Gemini, retry linking and perform the same read-only action. If the generic account-linking message remains, obtain its correlated client/server exchange error before changing auth policy. Check client availability and workspace/account restrictions separately.
6. Only after a successful authenticated read-only result should a separately authorized test exercise submission or email delivery. None was done here.
