# Municipal Grievance MCP

Independent Python MCP integration for the existing Nivaran backend. Uses the official MCP SDK, Streamable HTTP and an OAuth citizen-account bridge. No grievance database or administrative tools are added.

Endpoint: `https://dq8boqvd8dkmu.cloudfront.net/mcp` (deployment verification is recorded in TESTING_REPORT.md).

```sh
cd municipal-grievance-mcp
python -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
# Set the persistent secret, backend URL, public URL and reachable Redis.
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001 --no-access-log
```

Use HTTPS for remotely connected accounts. Bind development callbacks only to loopback. Never commit `.env` or share a service token as a citizen login. Production runs with the supplied Dockerfile and compose configuration.

Tools: classify_grievance, get_departments, get_locations, get_wards, prepare_grievance, reply_to_grievance, create_grievance, get_grievance_status. Ward directory is explicitly unsupported because the backend has no ward API.

Read EXISTING_SYSTEM_ANALYSIS.md and API_INVENTORY.md for the discovered system; SYSTEM_ARCHITECTURE.md for flows; MCP_TOOL_DOCUMENTATION.md for inputs/behavior; the separate ChatGPT and Gemini guides for client setup; AWS_DEPLOYMENT_GUIDE.md and SECURITY_REVIEW.md before operating publicly. WORKFLOW_AUDIT.md maps actors, defects and required actions.

From repository root, install SDK/runtime dependencies and pytest-asyncio, then run `python -m pytest`. No live credentials are required for unit/integration tests. Run Flutter tests in apps/mobile and build apps/admin separately. All registration tests must use staging or isolated in-memory backend state.
