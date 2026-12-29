# Existing-host staging and deployment gate

**Current:** the user subsequently approved the private-origin alternative on the
existing VPC/EC2 and a dedicated webhook credential. See
[DEPLOYMENT_STATUS.md](DEPLOYMENT_STATUS.md) for actual resources, validation and
remaining gates. The public HTTPS-origin/domain plan below is retained as the
original proposal, not the active deployment topology. Submission stays off.

Staging alone did not authorize listener/credential/security/CloudFront changes;
the later explicit approval authorized the private-origin resources recorded in
the status report. No live call or real grievance is authorized.

## Verified read-only AWS inventory

- CLI is available as `.venv/bin/python -m awscli`; the macOS PATH has no `aws`.
- Existing profile `nivaran-dev`, identity IAM user `vishalAgent`, account `661753830604`.
- Region `ap-south-1`; running EC2 `i-055611921a41c2d79`, **t3.small**, AZ `ap-south-1a`.
  Public DNS `ec2-13-201-215-140.ap-south-1.compute.amazonaws.com`; SSM Online.
  The older `t3.micro` runtime document is stale. CPU credit mode is **unlimited**.
- Existing SG `sg-0efe69ecfff8f5f4c`: port 8000 has public IPv4 ingress; port 8001
  is restricted to CloudFront prefix list `pl-9aa247f3`; SSH has an operator /32.
  No inbound 8002 or 443 rule was present. Existing rules are not changed here.
- Citizen CloudFront `EGDRO5Y4ASZ3F`, domain `dq8boqvd8dkmu.cloudfront.net`, Deployed.
  `/api/*` targets EC2:8000 over HTTP; `/mcp*` and account-bridge paths target
  EC2:8001 over HTTP. No Vapi path/origin exists. Preserve these behaviors.
- Existing backend checkout path in deployment scripts is `/opt/nivaran`;
  stack file `infra/docker/compose.ec2.yml`. The GitHub deployment job pulls **backend**,
  not main. Its helper also runs migrations, seeds/backfills and stops containers.
  **Do not run that helper for this adapter.** No push or existing stack restart is needed.
- AWS Free Tier read API reports ACTIVE/FREE, USD **133.111923** remaining at inspection,
  expiring **2027-06-23**. This is a snapshot, not a reservation or billing guarantee.
  Free-tier usage returned no rows; that does not mean existing services cost nothing.

## Reversible staging (separately authorized)

Copy only the adapter and its two local package dependencies to an isolated
`/opt/nivaran/vapi-staging/<source-digest>` directory via existing SSM access.
Build `nivaran-vapi-stage:<source-digest>` without altering existing image tags or
containers. Do not copy any .env, AWS config, key, credential, database or transcript.
Run only an offline container import smoke check with networking disabled.
Check existing API `http://127.0.0.1:8000/health` and MCP
`http://127.0.0.1:8001/health` before and after. Do not start the adapter's app until
approved credentials exist. The image's dependency installation uses existing CPU,
disk and network capacity and can consume credits; it provisions no AWS service.

## Exact production changes still requiring review/approval

Preferred topology uses the **same** EC2 instance, VPC and citizen distribution:

```
Vapi -- HTTPS + Bearer --> dq8boqvd8dkmu.cloudfront.net/webhooks/vapi
      -- validated HTTPS origin --> existing EC2 reverse proxy :443
      -- loopback --> 127.0.0.1:8002 adapter
      -- loopback --> 127.0.0.1:8000 existing intake API
```

1. **Origin DNS/TLS prerequisite:** choose an already-controlled origin hostname
   resolving to `13.201.215.140`, with a publicly trusted matching certificate.
   No controlled domain/certificate has been verified. CloudFront cannot use an
   arbitrary self-signed certificate or obtain a certificate for the AWS-owned EC2
   DNS name. A new paid domain must not be purchased. Until an existing/free usable
   domain and certificate are supplied, the exact HTTPS origin hostname is a blocker.
   The future origin is `https://<controlled-origin-hostname>:443`, not an invented
   reachable endpoint. Do not extend the public cleartext origin used by the old API
   for sensitive voice payloads and Bearer credentials.
2. **One webhook credential:** privately provision a random >=32-character ASCII
   value in a root-readable adapter environment file, and a saved Vapi Custom Bearer
   Credential using the same value (`Authorization`, Include Bearer Prefix on).
   No AWS key or role is needed by the adapter itself. Allowed existing assistant
   and org IDs must also be supplied privately. No credential was generated here.
3. **Host runtime:** run exactly one adapter process from its isolated release/image.
   `VAPI_NIVARAN_BASE_URL=http://127.0.0.1:8000`, backend timeout 20 seconds. For a Linux
   Docker runtime use host networking and explicitly override the image command to
   bind **127.0.0.1:8002**; no `-p` publication. Do not mount existing backend env files.
   Apply modest memory/CPU limits and check spare host capacity. No extra EC2/EBS,
   Redis, database, IAM role, queue or paid observability service is needed.
   `compose.ec2.example.yml` is the reviewable host-network/loopback runtime template.
   Keep `VAPI_SUBMISSION_ENABLED=0`; production confirmation remains disabled until
   actual authenticated inbound transcript delivery/timestamps are validated against
   an isolated stub with artifacts off. The caller's text/metadata must not be logged.
4. **HTTPS proxy:** on this host, route only `POST /webhooks/vapi` to loopback:8002;
   preserve Authorization, Content-Type and X-Call-Id. Disable request/access/body
   logging for the location, cap body at 256 KiB, disable proxy buffering/cache,
   and set upstream read timeout >=45 seconds. Do not proxy any other adapter paths.
   `nginx.origin.example.conf` is a review-only listener template, not an installed config.
5. **Ingress:** add exactly TCP **443** on existing SG `sg-0efe69ecfff8f5f4c` from
   CloudFront origin-facing prefix list **pl-9aa247f3**, never `0.0.0.0/0`. Do not open
   8002, broaden SSH, alter existing 8000/8001 rules or create a new VPC. Restrict the
   HTTPS virtual host by the controlled origin hostname; Bearer verification still
   protects the application from other CloudFront customers.
6. **CloudFront:** export the full current distribution configuration and ETag for
   rollback, then append origin ID `nivaran-vapi-https` with the controlled DNS name,
   HTTPS-only:443, TLSv1.2, read timeout 60 seconds. Add exact behavior
   `/webhooks/vapi`, HTTPS-only viewers, managed CachingDisabled
   `4135ea2d-6df8-44a3-9df3-4b5a84be39ad`, AllViewerExceptHostHeader
   `b689b0a8-53d0-40ab-baf2-68738e2966ac`, all seven CloudFront methods (the app only
   accepts POST), no edge rewrite/cache/logging for this path. Never overwrite
   existing API/MCP/auth/default behaviors. The URL is planned, **not live**.
7. **Dashboard:** reuse all five already-published tool IDs. Set the planned HTTPS URL
   and saved credential on the assistant **and each tool**. Verify timeout 45 survives
   reopening. Attach tools. Server messages `tool-calls`, `transcript`, `status-update`.
   Keep artifacts off, select a live transcriber, retain the existing voice/model.
   First approve/verify a mocked backend event test; do not call the real intake API
   or assign/use an inbound number until separately authorized.

If no usable origin domain/certificate exists, pause. A private CloudFront VPC origin
can avoid a public origin/TLS domain, and AWS documents no additional VPC-origin fee,
but eligibility of this existing host/subnet has not been established. It also creates
managed ENIs/service-linked IAM/SG resources. It is **not** part of this simple plan;
do not silently move the instance, create a VPC/subnet or add paid infrastructure.

## Cost gate

- Reuse avoids new fixed-price infrastructure, but does not make calls free. Existing
  EC2/EBS/public IPv4/CloudFront/RDS/SQS and backend AI usage already consume allowances
  or credits. Additional CPU, transfer, requests and model use can increase that draw.
  T3 Unlimited surplus CPU can incur additional metered usage. No resize or billing
  mode change is proposed. Account credit balance alone cannot set a zero-cost budget.
- Vapi's free phone number does **not** make AI calls free: hosting, model, voice,
  transcription and telephony consume Vapi credits/usage. AWS credits do not cover Vapi
  or separately billed model accounts. Vapi balance/auto-reload/entitlements have not
  been inspected. No call, purchase, auto-reload or account upgrade is authorized.
- Strict perpetual zero-cost operation cannot be guaranteed. For a limited trial,
  verify both credit balances and no paid-only features before approval, and set a
  reviewed call/minute/concurrency budget; enforcement/billing changes need approval.
  No billed Cost Explorer requests were made in this inspection.

References: [AWS Free Tier](https://aws.amazon.com/free/free-tier-faqs/),
[T3 Unlimited](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/burstable-performance-instances-unlimited-mode.html),
[Vapi usage billing](https://docs.vapi.ai/billing/pricing-and-success-packages),
[Vapi free-number limits](https://docs.vapi.ai/free-telephony),
[CloudFront VPC origins](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-vpc-origins.html).

## Rollback

Before changes, retain the full CloudFront config/ETag, proxy config, service/image
digest, current SG rules and API/MCP health results. To roll back after approved
activation: detach the five Vapi tools / restore prior assistant configuration;
remove only `/webhooks/vapi` and the new origin with the current ETag and wait for
Deployed; remove only the newly-added 443 prefix-list rule and proxy virtual host;
stop/remove only the Vapi container/service. Remove the dedicated credential in both
places only when unused. Remove the staging directory/image once no process uses it.
Do not roll back/restart the API/MCP, run DB migrations, modify cases or delete shared
AWS resources. Existing calls lose ephemeral state on adapter stop and cannot resume.
