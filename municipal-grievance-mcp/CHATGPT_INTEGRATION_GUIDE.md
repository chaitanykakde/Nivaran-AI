# ChatGPT integration

MCP endpoint: **https://dq8boqvd8dkmu.cloudfront.net/mcp**

Transport: official Python SDK Streamable HTTP, stateless JSON responses. Authentication: OAuth 2.1 authorization code + PKCE, scoped citizen account connection. Discovery: `https://dq8boqvd8dkmu.cloudfront.net/.well-known/oauth-authorization-server` and `/.well-known/oauth-protected-resource/mcp`. Use discovery rather than manually sharing a service token. The OAuth form uses the existing citizen account credentials through the municipal backend. The integration does not use the supplied Brevo key for AI access.

## Administrator connection
1. Open ChatGPT web and the Apps/Plugins area. Use the custom MCP creation option available to your account/workspace; authorized workspace admins may need to enable creation permission.
2. Set a name such as “Nivaran Municipal Grievances”, the endpoint above, and OAuth authentication.
3. Let the client discover registration and OAuth endpoints; sign in on the municipal consent page and authorize.
4. Inspect the eight tools. Test read-only department/location discovery first.
5. In staging, prepare a drainage complaint, respond to missing-field questions, review the returned draft, then explicitly approve registration. Verify the actual returned reference against the backend and retrieve its status from the same account.
6. Revoke the connection and confirm tool access fails. Test a second account: it must not read the first citizen’s case.

Use only test/staging records for registration testing. A deployed endpoint and protocol tests do not prove an actual ChatGPT account connection; record that separately in TESTING_REPORT.md. Public distribution depends on current app review/submission rules, app privacy policy, workspace permissions and supported accounts. An internal connection is not public listing approval. Availability can differ by account plan, region, workspace policy and web/mobile surface; do not promise availability to every citizen.

Refresh access is bounded by the existing citizen JWT lifetime; expired municipal sessions require reconnecting. The consent screen does not create citizen accounts; use the citizen site to register and verify email first.

Sources checked during development:
- [OpenAI custom MCP connection guide](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)
- [OpenAI custom MCP server documentation](https://developers.openai.com/api/docs/guides/custom-mcp-server)
- [Apps SDK overview](https://help.openai.com/en/articles/12515353-building-with-the-apps-sdk)
