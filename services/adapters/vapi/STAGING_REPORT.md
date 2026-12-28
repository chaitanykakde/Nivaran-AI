# Existing EC2 staging result

Historical staging checkpoint. For the subsequently approved private-origin
validation deployment, read [DEPLOYMENT_STATUS.md](DEPLOYMENT_STATUS.md).

Status: **staged successfully; not activated or publicly deployed**.

| Item | Verified result |
|---|---|
| Target | Existing `i-055611921a41c2d79`, Mumbai, t3.small |
| Directory | `/opt/nivaran/vapi-staging/eee30dd1ef54` |
| Image tag | `nivaran-vapi-stage:eee30dd1ef54` |
| Image ID | `sha256:93ed0c8bf51a8190d64e728b9aa80ac5e5cc953d2ca80c6b5fc6dac14ebc93d5` |
| Archive | Source SHA-256 verified on host before extraction |
| Smoke test | Production image imports all five tools; `--network none`; exited successfully |
| Local tests | 31 adapter tests; 148 including focused intake/privacy/contracts regressions passed |
| Existing API | `/health` returned `ok` before and after; Docker reported healthy |
| Existing MCP | `/health` returned `ok` before and after; Docker reported healthy |
| Disk | 3.8 GiB available before, 3.7 GiB after; 91% used |
| Adapter listeners | None started |
| Credentials / AWS access settings | None created/configured/changed |
| Public route / CloudFront | No change |
| Real calls / grievances | None |

The staged image contains the default-off `VAPI_SUBMISSION_ENABLED` switch. No
runtime environment file was copied or created. No existing image tag, compose
stack, database or container was modified by the staging commands. API uptime
changed between the health checkpoints; staging did not issue an existing-container
restart command, and these point checks do not prove uninterrupted uptime.

The later local `compose.ec2.example.yml` and `nginx.origin.example.conf` are review
templates, not activated host configuration. Runtime code in the staged image is
the tested adapter. Hosted Vapi transcript delivery/auth/timestamps remain unverified.
Local tests use synthetic mocked HTTP, not a real call or real intake service.

## Planned endpoint and remaining gates

Planned viewer URL: `https://dq8boqvd8dkmu.cloudfront.net/webhooks/vapi` — **not live**.
Origin: `https://<existing-controlled-origin-hostname>:443` — an owned DNS name and
trusted matching certificate have not been identified. Public cleartext origin is
not proposed. Backend on this host is reachable using the host-network/loopback
template, with `VAPI_NIVARAN_BASE_URL=http://127.0.0.1:8000` and the adapter bound only
to `127.0.0.1:8002`; plain HTTP is confined to host loopback.

Authentication: a dedicated >=32-character random ASCII Bearer value privately
matched between `VAPI_WEBHOOK_SECRET` and the saved Vapi Custom Credential; header
`Authorization`, Include Bearer Prefix on. Allowlist the existing Vapi assistant/org
IDs. Credential provisioning is pending approval; no token is included in this report.

Ingress: add only TCP 443 from CloudFront prefix list `pl-9aa247f3` to existing SG
`sg-0efe69ecfff8f5f4c`, after approval. Do not publish 8002, broaden existing ingress,
create a VPC, or create paid infrastructure. Then append the exact CloudFront behavior
and HTTPS-only origin described in DEPLOYMENT_PLAN.md, preserving all existing routes.

Keep real submission disabled until actual inbound final user events, timestamp
ordering and saved-credential delivery are verified against an isolated stub with
Vapi artifacts off. No such live test is authorized or claimed in this report.

## Staging-only rollback

No running Vapi service needs stopping. After checking no later process has adopted
this image/directory, the isolated artifacts can be removed with:

```sh
docker image rm nivaran-vapi-stage:eee30dd1ef54
rm -rf -- /opt/nivaran/vapi-staging/eee30dd1ef54
```

These commands have **not** been run. They do not prune shared Docker data or touch
the API/MCP. Future activation rollback is in DEPLOYMENT_PLAN.md.
