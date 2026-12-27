# Gemini integration

## A. Direct MCP in supported clients
Gemini CLI supports remote HTTP MCP servers and OAuth. Configure its `mcpServers` entry with `httpUrl: "https://dq8boqvd8dkmu.cloudfront.net/mcp"`, then use its MCP authentication flow (`/mcp auth`) and municipal account consent. Check current CLI documentation for version-specific configuration. The Google Gen AI Python SDK also documents MCP session integration; this is an API/developer application path, not automatic access from the consumer Gemini mobile app.

[Official Gemini CLI MCP guide](https://google-gemini.github.io/gemini-cli/docs/tools/mcp-server)
[Official Google Gen AI SDK MCP support](https://github.com/googleapis/python-genai/blob/main/README.md)

## B. Gemini API function calling adapter
`app/gemini_adapter.py` supplies schema mapping and manual dispatch. A server-side Gemini application can discover MCP tools/list, translate input schemas into function declarations, and execute selected functions through an authenticated MCP ClientSession. This preserves the same municipal APIs, ownership checks and confirmation gate. Do not create an alternate registration implementation or place Brevo/backend credentials in a mobile client.

Use manual function execution for prepare/create: show the review in your UI, collect an explicit citizen action, and only then dispatch create_grievance with citizen_confirmed=true and the exact review ticket. Do not let automatic function calling invent citizen consent. Pass provider function-call identifiers/signatures back according to the current Google SDK. Keep OAuth credentials per citizen/session; never use one account for all users.

[Official function-calling documentation](https://docs.cloud.google.com/gemini/platform/models/tools/function-calling)

## Platforms and limits
Gemini CLI is a developer client. Gemini API applications can build their own web/mobile interfaces subject to Google account, project, billing, model and regional availability. This work does not establish consumer Gemini web/mobile custom connector eligibility or public distribution. No claim is made that every Gemini mobile user can paste a custom MCP URL. Validate target product support before rollout. Provider-specific in-product testing remains distinct from generic MCP protocol testing.
